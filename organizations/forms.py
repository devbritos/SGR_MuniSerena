from django import forms
from django.contrib.auth.forms import UsernameField
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.db.models import Q
from events.validators import normalize_chilean_rut
from personal.models import Delegation
from .community_forms import MemberDetailsForm, clean_person_name
from .models import Organization, OrganizationLeader

class StyledForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-check-input' if isinstance(field.widget, forms.CheckboxInput) else 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs['rows'] = 3

class OrganizationForm(StyledForm):
    class Meta:
        model = Organization
        fields = ['delegation', 'name', 'rut', 'registry_number', 'organization_type', 'territory', 'address', 'phone', 'email', 'status', 'observations']
    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        fn = user.functionary
        allowed = Q(state='ACTIVO', deleted_at__isnull=True)
        if self.instance.pk:
            allowed |= Q(pk=self.instance.delegation_id)
        self.fields['delegation'].queryset = Delegation.objects.filter(allowed)
        self.fixed_delegation = None
        if not (user.is_staff or user.is_superuser or fn.has_global_scope):
            self.fields['delegation'].queryset = self.fields['delegation'].queryset.filter(pk=fn.delegation_id)
            self.fields['delegation'].disabled = True
            self.initial['delegation'] = fn.delegation_id
            self.fixed_delegation = fn.delegation
        elif not self.instance.pk:
            self.initial.setdefault('delegation', fn.delegation_id)
        if self.instance.pk:
            self.fields['delegation'].disabled = True
            self.fixed_delegation = self.instance.delegation
        self.fields['rut'].help_text = 'Si se informa, se valida su dígito verificador. No es obligatorio para organizaciones en formación.'
        self.fields['organization_type'].widget.attrs['placeholder'] = 'Ej.: Junta de vecinos, club deportivo o agrupación cultural'
    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if not name:
            raise forms.ValidationError('Ingresa el nombre de la organización.')
        return name
    def clean_rut(self):
        value = (self.cleaned_data.get('rut') or '').strip()
        return normalize_chilean_rut(value) if value else None
    def clean(self):
        data = super().clean()
        if data.get('rut') and data.get('delegation'):
            if Organization.objects.filter(delegation=data['delegation'], rut=data['rut']).exclude(pk=self.instance.pk).exists():
                self.add_error('rut', 'Ya existe una organización con este RUT en la delegación.')
        return data

class OrganizationRegistrationForm(OrganizationForm):
    portal_username = UsernameField(label='Usuario del portal', max_length=150, validators=[
        UnicodeUsernameValidator(),
    ], widget=forms.TextInput(attrs={'autocomplete': 'off'}))
    portal_password = forms.CharField(
        label='Contraseña inicial', strip=False, max_length=128,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )

    def clean_portal_username(self):
        username = self.cleaned_data['portal_username']
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('Este nombre de usuario ya está en uso.')
        return username

    def clean(self):
        data = super().clean()
        if data.get('portal_password'):
            user = User(username=data.get('portal_username', ''), email=data.get('email', ''),
                        first_name='Administrador', last_name=data.get('name', '')[:150])
            try:
                validate_password(data['portal_password'], user)
            except ValidationError as error:
                self.add_error('portal_password', error)
        return data


class InitialLeaderForm(MemberDetailsForm):
    def __init__(self, *args, position, **kwargs):
        super().__init__(*args, prefix=position.value.lower(), empty_permitted=True,
                         use_required_attribute=False, **kwargs)
        self.position = position
        for field in self.fields.values():
            field.required = True


class LeaderForm(StyledForm):
    rut = forms.CharField(label='RUT', max_length=12, widget=forms.TextInput(attrs={
        'placeholder': '12.345.678-5',
    }))
    names = forms.CharField(label='Nombres', max_length=75)
    lastnames = forms.CharField(label='Apellidos', max_length=100)
    cargo = forms.ChoiceField(
        label='Cargo de la directiva',
        choices=[('', 'Selecciona un cargo'), *OrganizationLeader.BoardPosition.choices],
    )

    class Meta:
        model = OrganizationLeader
        fields = ['rut', 'names', 'lastnames', 'cargo', 'phone', 'email', 'starts_on', 'ends_on', 'is_active', 'observations']
        widgets = {name: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}) for name in ['starts_on', 'ends_on']}

    def __init__(self, *args, organization, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.organization = organization
        if self.instance.member_id:
            member = self.instance.member
            self.initial.update(rut=member.rut, names=member.names, lastnames=member.lastnames)
            if member.rut:
                self.fields['rut'].disabled = True
        elif self.instance.pk:
            names, _, lastnames = self.instance.name.partition(' ')
            self.initial.update(names=names, lastnames=lastnames)
        if self.instance.pk:
            self.initial['cargo'] = self.instance.board_position or next((
                code for code, labels in OrganizationLeader.LEGACY_POSITIONS.items()
                if self.instance.position.casefold() in {label.casefold() for label in labels}
            ), None)

    def clean_rut(self):
        return normalize_chilean_rut(self.cleaned_data['rut'])

    def clean_names(self):
        return clean_person_name(self.cleaned_data['names'])

    def clean_lastnames(self):
        return clean_person_name(self.cleaned_data['lastnames'])

    clean_phone = MemberDetailsForm.clean_phone


class ExistingAttentionForm(forms.Form):
    attention = forms.ModelChoiceField(queryset=None, label='Atención existente')

    def __init__(self, *args, queryset, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['attention'].queryset = queryset


class AttentionSearchForm(forms.Form):
    q = forms.CharField(required=False, label='Número, solicitante, contacto o descripción', widget=forms.TextInput(attrs={'class': 'form-control', 'type': 'search'}))
    date_from = forms.DateField(required=False, label='Desde', widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))
    date_to = forms.DateField(required=False, label='Hasta', widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))

    def clean(self):
        data = super().clean()
        if data.get('date_from') and data.get('date_to') and data['date_from'] > data['date_to']:
            self.add_error('date_to', 'La fecha final no puede ser anterior a la inicial.')
        return data
