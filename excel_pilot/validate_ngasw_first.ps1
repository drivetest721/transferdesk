param([string]$WorkbookName='NGASW_First_Interbank_Then_Intercompany.xlsx')
$ErrorActionPreference = 'Stop'
$ngExcel=$null
$ngBook=$null
try {
    $ngExcel=New-Object -ComObject Excel.Application
    $ngExcel.Visible=$false
    $ngExcel.DisplayAlerts=$false
    $ngBook=$ngExcel.Workbooks.Open((Resolve-Path (Join-Path $PSScriptRoot ('output/'+$WorkbookName))).Path,0,$true)
    $rows=Get-Content (Join-Path $PSScriptRoot 'output/ngasw_first_test.json') | ConvertFrom-Json
    $ib=$ngBook.Worksheets.Item('Step 1 Interbank')
    $ic=$ngBook.Worksheets.Item('Step 2 Intercompany')
    $rv=$ngBook.Worksheets.Item('NGASW Review')
    $ngExcel.CalculateFull()
    $initial=$ic.Cells.Item([int]$rows.intercompanyRow,17).Text
    if ($initial -ne 'Hold - review interbank first') {throw "Stage order failed: $initial"}
    $ic.Cells.Item([int]$rows.intercompanyRow,16).Value2='Confirmed'
    $ngExcel.CalculateFull()
    $early=$ic.Cells.Item([int]$rows.intercompanyRow,17).Text
    if ($early -ne 'CONFLICT: resolve interbank first') {throw "Early confirmation not flagged: $early"}
    $ic.Cells.Item([int]$rows.intercompanyRow,16).Value2='Pending'
    $ib.Cells.Item([int]$rows.interbankRow,16).Value2='Confirmed'
    $ngExcel.CalculateFull()
    $eliminated=$ic.Cells.Item([int]$rows.intercompanyRow,17).Text
    $queue=$rv.Cells.Item([int]$rows.reviewRow,9).Text
    if ($eliminated -ne 'Eliminated by confirmed interbank') {throw "Elimination failed: $eliminated"}
    if ($queue -ne 'Eliminated - interbank confirmed') {throw "Queue failed: $queue"}
    $rejectionResult='Not tested in earlier workbook'
    $reuseResult='Not tested in earlier workbook'
    if ($WorkbookName -eq 'NGASW_Complete_Review.xlsx') {
        $ib.Cells.Item([int]$rows.interbankRow,16).Value2='Pending'
        $scenarios=Get-Content (Join-Path $PSScriptRoot 'output/complete_review_test_scenarios.json') | ConvertFrom-Json
        foreach ($r in $scenarios.rejectRows) {$ic.Cells.Item([int]$r,16).Value2='Rejected'}
        $ngExcel.CalculateFull()
        $rejectionResult=$rv.Cells.Item([int]$scenarios.rejectReviewRow,9).Text
        if ($rejectionResult -ne 'No remaining counterpart - investigate') {throw "Rejected alternatives queue failed: $rejectionResult"}
        foreach ($r in $scenarios.rejectRows) {$ic.Cells.Item([int]$r,16).Value2='Pending'}
        foreach ($r in $scenarios.reuse.rows) {$ic.Cells.Item([int]$r,16).Value2='Confirmed'}
        $ngExcel.CalculateFull()
        $reuseResult=$rv.Cells.Item([int]$scenarios.reuse.reviewRow,9).Text
        if ($reuseResult -ne 'CONFLICT - review approvals') {throw "Reused counterpart queue failed: $reuseResult"}
        foreach ($r in $scenarios.reuse.rows) {$ic.Cells.Item([int]$r,16).Value2='Pending'}
        $ngExcel.CalculateFull()
        foreach ($name in @('NGASW Review','Step 1 Interbank','Step 2 Intercompany')) {
            $current=$ngBook.Worksheets.Item($name)
            $column=if ($name -eq 'NGASW Review') {'I'} else {'Q'}
            foreach ($value in $current.Range(($column+'2:'+$column+$current.UsedRange.Rows.Count)).Value2) {
                if ($value -is [int] -and $value -lt 0) {throw "Formula error on $name"}
            }
        }
    }
    [PSCustomObject]@{Workbook=$WorkbookName;Opened=$true;InitialIntercompany=$initial;PrematureConfirmation=$early;AfterInterbankConfirmation=$eliminated;Queue=$queue;AllOptionsRejected=$rejectionResult;ReusedCounterpartQueue=$reuseResult;ChangesSaved=$false} |
        ConvertTo-Json | Set-Content (Join-Path $PSScriptRoot 'output/ngasw_first_excel_validation.json')
    Get-Content (Join-Path $PSScriptRoot 'output/ngasw_first_excel_validation.json')
} finally {
    if ($ngBook) {$ngBook.Close($false)}
    if ($ngExcel) {$ngExcel.Quit();[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($ngExcel)}
}
