# Run as Administrator on each Windows 10/11 computer:
#   .\windows-add-printer.ps1 -Server 192.168.1.10 -Printer Office -PrinterIP 192.168.1.50
# Adds the controlled printer and removes old direct connections to that printer's IP.
# Every other printer, including personal ones, is left exactly as it is.
param([Parameter(Mandatory)][string]$Server, [Parameter(Mandatory)][string]$Printer, [Parameter(Mandatory)][string]$PrinterIP)
#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$url = "http://${Server}:631/printers/$Printer"
Add-Printer -IppURL $url
Write-Host "Added $url"

$ports = @(Get-PrinterPort | Where-Object { $_.PrinterHostAddress -eq $PrinterIP } | ForEach-Object Name)
Get-Printer | Where-Object { $ports -contains $_.PortName } | ForEach-Object {
  Write-Host "Removing old direct connection: $($_.Name)"
  Remove-Printer -InputObject $_
}
Write-Host 'Printers now on this computer:'
Get-Printer | Format-Table Name, PortName
