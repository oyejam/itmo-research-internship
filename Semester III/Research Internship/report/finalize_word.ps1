# finalize_word.ps1 - let Microsoft Word itself fill in the fields of the thesis document.
#
# build_docx.py writes the table of contents, list of figures and list of tables as real Word fields.
# This script opens the file in Word, builds those fields (so that titles and page numbers are exactly
# what Word computes for this layout), refreshes every other field, and saves the document, so that
# nobody has to right-click and choose "Update Field".
#
# Usage:  powershell -File finalize_word.ps1 <path to Report_ResearchInternship.docx> [<path of a PDF to export>]
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [string]$Pdf = ""
)
$ErrorActionPreference = 'Stop'
$Docx = (Resolve-Path $Docx).Path
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($Docx, $false, $false)
    $doc.SetCompatibilityMode(15)      # current Word format, so no "Compatibility Mode" banner
    $doc.Repaginate()
    # two passes: building the lists can move the body onto a different page count
    for ($pass = 1; $pass -le 2; $pass++) {
        foreach ($t in $doc.TablesOfContents) { $t.Update() }
        foreach ($t in $doc.TablesOfFigures) { $t.Update() }
        $doc.Fields.Update() | Out-Null
        $doc.Repaginate()
    }
    $toc = $doc.TablesOfContents.Count
    $tof = $doc.TablesOfFigures.Count
    $pages = $doc.ComputeStatistics(2)
    $doc.Save()
    if ($Pdf -ne "") { $doc.ExportAsFixedFormat($Pdf, 17) }
    $doc.Close($false)
    "Word updated $toc table of contents and $tof lists of figures/tables; $pages pages; saved $Docx"
}
finally {
    $word.Quit()
}
