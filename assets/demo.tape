Output assets/demo.gif

Set Shell bash
Set FontSize 16
Set Width 1040
Set Height 580
Set Theme "Catppuccin Mocha"
Set FontFamily "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

Hide
Type "cd /workspace && source .venv/bin/activate"
Enter
Sleep 500ms

Show
Type "mcpforge new myserver -o /tmp/vhs-mcpforge-demo"
Enter
Sleep 2s

Type "bash scripts/vhs_inspect_demo.sh"
Enter
Sleep 3s