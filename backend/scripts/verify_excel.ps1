# Recalculate an exported IPO Working in real Excel (COM) and print every parity check and any error cells.
# Usage: powershell -ExecutionPolicy Bypass -File scripts/verify_excel.ps1 -Path <full path to .xlsx>
param([string]$Path)
$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false; $xl.DisplayAlerts = $false
try {
  $wb = $xl.Workbooks.Open($Path, 0, $true)
  $xl.CalculateFull()
  $ws = $wb.Worksheets.Item("IPO Working")
  for ($r = 5; $r -le 36; $r++) {
    $a = $ws.Cells.Item($r,1).Text; if (-not $a) { continue }
    "{0,-42} | {1,16} | {2,16} | {3}" -f $a, $ws.Cells.Item($r,3).Text, $ws.Cells.Item($r,4).Text, $ws.Cells.Item($r,6).Text
  }
  $fs = $wb.Worksheets.Item("Financials")
  "--- Financials"
  for ($r = 5; $r -le 30; $r++) {
    $a = $fs.Cells.Item($r,1).Text; if (-not $a) { continue }
    "{0,-42} | {1,12} | {2,12} | {3,12} | {4,12}" -f $a, $fs.Cells.Item($r,2).Text, $fs.Cells.Item($r,3).Text, $fs.Cells.Item($r,4).Text, $fs.Cells.Item($r,5).Text
  }
  "--- error cells in workbook"
  $n = 0
  foreach ($s in $wb.Worksheets) {
    $used = $s.UsedRange
    foreach ($c in $used.Cells) { if ($c.Text -like "#*") { $n++; "  {0}!{1} = {2}" -f $s.Name, $c.Address(0,0), $c.Text } }
  }
  "error cells: $n"
  $wb.Close($false)
} finally { $xl.Quit(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($xl) | Out-Null }
