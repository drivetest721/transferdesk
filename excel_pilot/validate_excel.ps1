$ErrorActionPreference = 'Stop'
$excelPilotApp = $null
$pilotBook = $null
try {
    $excelPilotApp = New-Object -ComObject Excel.Application
    $excelPilotApp.Visible = $false
    $excelPilotApp.DisplayAlerts = $false
    $pilotPath = (Resolve-Path (Join-Path $PSScriptRoot 'output/Augusta_NGASW_Intercompany_Review.xlsx')).Path
    $pilotBook = $excelPilotApp.Workbooks.Open($pilotPath, 0, $true)
    $reviewSheet = $pilotBook.Worksheets.Item('Review Decisions')
    $testRows = Get-Content (Join-Path $PSScriptRoot 'output/review_test_rows.json') | ConvertFrom-Json
    $reviewSheet.Cells.Item([int]$testRows[0], 2).Value2 = 'Confirmed'
    $excelPilotApp.CalculateFull()
    $singleStatus = $reviewSheet.Cells.Item([int]$testRows[0], 9).Text
    if ($singleStatus -like 'CONFLICT*') { throw 'Single approval incorrectly flagged' }
    $reviewSheet.Cells.Item([int]$testRows[1], 2).Value2 = 'Confirmed'
    $excelPilotApp.CalculateFull()
    $conflictStatus = $reviewSheet.Cells.Item([int]$testRows[0], 9).Text
    if ($conflictStatus -notlike 'CONFLICT*') { throw 'Conflict formula failed' }
    $summarySheet = $pilotBook.Worksheets.Item('Reconciliation Summary')
    $summarySheet.PageSetup.Orientation = 2
    $summarySheet.PageSetup.Zoom = $false
    $summarySheet.PageSetup.FitToPagesWide = 1
    $summarySheet.PageSetup.FitToPagesTall = 1
    $summarySheet.ExportAsFixedFormat(0, (Join-Path (Split-Path $pilotPath) 'Summary_Preview.pdf'))
    [PSCustomObject]@{ExcelOpened=$true;SheetCount=$pilotBook.Worksheets.Count;SingleApproval=$singleStatus;ConflictingApproval=$conflictStatus} |
        ConvertTo-Json | Set-Content (Join-Path $PSScriptRoot 'output/excel_validation.json')
    Get-Content (Join-Path $PSScriptRoot 'output/excel_validation.json')
} finally {
    if ($pilotBook) { $pilotBook.Close($false) }
    if ($excelPilotApp) {
        $excelPilotApp.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excelPilotApp)
    }
}
