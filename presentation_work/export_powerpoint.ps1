$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$pptPath = Join-Path $taskRoot 'entregables\Sistema_de_Gestion_Municipalidad_La_Serena.pptx'
$pdfPath = Join-Path $taskRoot 'entregables\Sistema_de_Gestion_Municipalidad_La_Serena.pdf'
$previewPath = Join-Path $PSScriptRoot 'rendered'
New-Item -ItemType Directory -Path $previewPath -Force | Out-Null
$pptApp = $null
$pptDeck = $null
try {
    $pptApp = New-Object -ComObject PowerPoint.Application
    $pptDeck = $pptApp.Presentations.Open($pptPath, $true, $false, $false)
    foreach ($pptSlide in $pptDeck.Slides) {
        foreach ($pptShape in $pptSlide.Shapes) {
            if ($pptShape.HasTextFrame -and $pptShape.TextFrame.HasText) {
                $taskTextRange = $pptShape.TextFrame.TextRange
                $taskOverflow = $taskTextRange.BoundTop + $taskTextRange.BoundHeight - $pptShape.Top - $pptShape.Height
                if ($taskOverflow -gt 3) {
                    Write-Output ('TEXT OVERFLOW slide ' + $pptSlide.SlideIndex + ': ' + [Math]::Round($taskOverflow,1) + ' pt: ' + $taskTextRange.Text.Substring(0,[Math]::Min(70,$taskTextRange.Text.Length)))
                }
            }
        }
    }
    $pptDeck.Export($previewPath, 'PNG', 1600, 900)
    $pptDeck.SaveAs($pdfPath, 32)
    Write-Output ('Slides rendered: ' + $pptDeck.Slides.Count)
    Write-Output $pdfPath
} finally {
    if ($null -ne $pptDeck) { $pptDeck.Close(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($pptDeck) | Out-Null }
    if ($null -ne $pptApp) { [System.Runtime.InteropServices.Marshal]::ReleaseComObject($pptApp) | Out-Null }
}
