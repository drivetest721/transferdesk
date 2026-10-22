$ErrorActionPreference = 'Stop'
$mappingExcel = $null
$mappingBook = $null
try {
    $mappingExcel = New-Object -ComObject Excel.Application
    $mappingExcel.Visible = $false
    $mappingExcel.DisplayAlerts = $false
    $path = (Resolve-Path (Join-Path $PSScriptRoot 'output/Augusta_NGASW_Transaction_Mapping.xlsx')).Path
    $mappingBook = $mappingExcel.Workbooks.Open($path, 0, $true)
    $sheet = $mappingBook.Worksheets.Item('Transaction Mapping')
    $test = Get-Content (Join-Path $PSScriptRoot 'output/mapping_test_rows.json') | ConvertFrom-Json
    $row = [int]$test.row
    $sheet.Cells.Item($row,13).Value2 = 'INVALID-ID'
    $mappingExcel.CalculateFull()
    $invalid = $sheet.Cells.Item($row,22).Text
    if ($invalid -ne 'Unknown transaction ID') { throw "Invalid-ID check failed: $invalid" }
    $sheet.Cells.Item($row,13).Value2 = $test.target
    $sheet.Cells.Item($row,14).Value2 = 'Confirmed'
    $mappingExcel.CalculateFull()
    $valid = $sheet.Cells.Item($row,22).Text
    if ($valid -ne 'Check currency, purpose and source evidence') { throw "Valid mapping check failed: $valid" }
    $sheet.Cells.Item([int]$test.otherRow,13).Value2 = $test.target
    $sheet.Cells.Item([int]$test.otherRow,14).Value2 = 'Confirmed'
    $mappingExcel.CalculateFull()
    $conflict = $sheet.Cells.Item($row,22).Text
    if ($conflict -ne 'CONFLICT: counterpart reused') { throw "Reuse check failed: $conflict" }
    [PSCustomObject]@{Opened=$true;InvalidID=$invalid;ValidMapping=$valid;ReusedCounterpart=$conflict;TestChangesSaved=$false} |
        ConvertTo-Json | Set-Content (Join-Path $PSScriptRoot 'output/mapping_excel_validation.json')
    Get-Content (Join-Path $PSScriptRoot 'output/mapping_excel_validation.json')
} finally {
    if ($mappingBook) { $mappingBook.Close($false) }
    if ($mappingExcel) {
        $mappingExcel.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($mappingExcel)
    }
}
