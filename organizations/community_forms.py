import re
import unicodedata
import uuid

from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from events.validators import normalize_chilean_rut
from .models import NeighborhoodMember, OrganizationLeader


class MemberProfileForm(forms.ModelForm):
    class Meta:
        model = NeighborhoodMember
        fields = ['names', 'lastnames', 'email', 'phone']
        widgets = {field: forms.TextInput(attrs={'class': 'form-control'}) for field in fields}
        widgets['email'] = forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'})

    def clean_names(self):
        return self.cleaned_data['names'].strip()

    def clean_lastnames(self):
        return self.cleaned_data['lastnames'].strip()


def clean_person_name(value):
    name = unicodedata.normalize('NFC', ' '.join(value.split()))
    parts = re.split(r"[ '\u2019-]", name)
    if any(
        not part or not part[0].isalpha()
        or any(not (char.isalpha() or unicodedata.category(char).startswith('M')) for char in part)
        for part in parts
    ):
        raise ValidationError('Usa letras, espacios, guiones o apóstrofes.')
    return name


class MemberDetailsForm(MemberProfileForm):
    class Meta(MemberProfileForm.Meta):
        fields = ['rut', *MemberProfileForm.Meta.fields]
        widgets = {
            **MemberProfileForm.Meta.widgets,
            'rut': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '12.345.678-5'}),
            'phone': forms.TextInput(attrs={
                'class': 'form-control', 'type': 'tel', 'autocomplete': 'tel',
                'placeholder': '+56 9 1234 5678',
            }),
        }

    def clean_names(self):
        return clean_person_name(self.cleaned_data['names'])

    def clean_lastnames(self):
        return clean_person_name(self.cleaned_data['lastnames'])

    def clean_phone(self):
        phone = self.cleaned_data['phone']
        if not phone:
            return phone
        compact = re.sub(r'[ ()-]', '', phone)
        match = re.fullmatch(r'(?:\+?56)?([2-9][0-9]{8})', compact)
        if not match:
            raise ValidationError('Ingresa un teléfono chileno de 9 dígitos, con o sin +56.')
        return f'+56{match[1]}'

    def clean_rut(self):
        value = self.cleaned_data['rut']
        return normalize_chilean_rut(value) if value else None

class MemberForm(MemberDetailsForm):
    submission_token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)

    class Meta(MemberDetailsForm.Meta):
        fields = [*MemberDetailsForm.Meta.fields, 'is_active']

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if self.instance.pk:
            self.fields.pop('submission_token')
        else:
            self.fields.pop('is_active')
        if not self.instance.user_id or self.instance.rut:
            for field in ('rut', 'email', 'phone'):
                self.fields[field].required = True

    def clean(self):
        data = super().clean()
        rut = data.get('rut')
        if rut:
            existing = self.actor.organization.neighbors.filter(rut=rut).exclude(pk=self.instance.pk)
            if not self.instance.pk and data.get('submission_token'):
                existing = existing.exclude(submission_token=data['submission_token'])
            if existing.exists():
                self.add_error('rut', 'Este RUT ya está registrado en la junta.')
        if self.instance.pk == self.actor.pk and data.get('is_active') is False:
            self.add_error('is_active', 'Conserva activa tu cuenta de administración de la junta.')
        return data


class MemberContactForm(MemberDetailsForm):
    class Meta(MemberDetailsForm.Meta):
        fields = ['email', 'phone']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            field.required = bool(getattr(self.instance, name))


class BoardForm(forms.Form):
    president = forms.ModelChoiceField(queryset=NeighborhoodMember.objects.none(), required=False, label='Presidente')
    secretary = forms.ModelChoiceField(queryset=NeighborhoodMember.objects.none(), required=False, label='Secretario')
    treasurer = forms.ModelChoiceField(queryset=NeighborhoodMember.objects.none(), required=False, label='Tesorero')
    POSITIONS = {'president': OrganizationLeader.BoardPosition.PRESIDENT,
                 'secretary': OrganizationLeader.BoardPosition.SECRETARY,
                 'treasurer': OrganizationLeader.BoardPosition.TREASURER}

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        self.organization = organization
        members = organization.neighbors.filter(is_active=True, deleted_at__isnull=True).order_by('lastnames', 'names')
        existing = {leader.board_position: leader.member_id for leader in organization.leaders.filter(board_position__isnull=False, deleted_at__isnull=True)}
        for field, position in self.POSITIONS.items():
            self.fields[field].queryset = members
            self.fields[field].label_from_instance = lambda member: member.full_name
            self.fields[field].widget.attrs['class'] = 'form-select'
            self.fields[field].empty_label = 'Sin asignar'
            self.initial[field] = existing.get(position)

    def clean(self):
        data = super().clean()
        assigned = [member.pk for member in data.values() if member]
        if len(assigned) != len(set(assigned)):
            raise ValidationError('Cada cargo debe asignarse a un vecino distinto.')
        selected = [field for field in self.POSITIONS if data.get(field)]
        if selected:
            legacy = self.organization.leaders.filter(
                deleted_at__isnull=True, is_active=True,
            ).filter(Q(ends_on__isnull=True) | Q(ends_on__gte=timezone.localdate()))
            for field in selected:
                if legacy.filter(OrganizationLeader.legacy_position_filter(self.POSITIONS[field])).exists():
                    self.add_error(field, 'Este cargo ya tiene un dirigente registrado. Cierra su período desde Organizaciones.')
        return data


class CommunityLetterForm(forms.Form):
    submission_token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)
    subject = forms.CharField(label='¿Qué solicita o informa la junta?', max_length=10000, widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 6, 'placeholder': 'Describe la solicitud con la información necesaria para que la delegación pueda responder.'}))
    contact_phone = forms.CharField(label='Teléfono de contacto (opcional)', required=False, max_length=30, widget=forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'tel'}))
    activity_date = forms.CharField(label='Fecha de la actividad (opcional)', required=False, max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Solo si tu solicitud se relaciona con una actividad.'}))
