$WshShell = New-Object -comObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut('C:\Users\Harish Mallipeddi\Desktop\Ultron.lnk')
$Shortcut.TargetPath = 'C:\Users\Harish Mallipeddi\OpenUltron\start_ultron.bat'
$Shortcut.WorkingDirectory = 'C:\Users\Harish Mallipeddi\OpenUltron'
$Shortcut.IconLocation = 'C:\Users\Harish Mallipeddi\OpenUltron\assets\ultron-banner.png'
$Shortcut.Description = 'Launch Ultron Voice Assistant'
$Shortcut.Save()