# Set up computers

You need administrator rights on the computer.

1. Open `https://YOUR-SERVER:8443/install` and install the app. The browser warns the first time because the server
   made its own certificate.

   <img src="images/install.png" width="560" alt="Install page with download buttons for Windows and Mac and short steps">

2. Sign in at `https://YOUR-SERVER:8443` and download the setup file under **Computers and printers**.
3. In the app, choose the setup file and type the computer's location.

   <img src="images/app-setup.png" width="430" alt="Set up window with a Choose setup file button and a location field">

4. Add each controlled printer. This also removes old direct connections to that printer's IP. Every other printer
   is left alone.

   Windows, in PowerShell as Administrator:

       .\client-setup\windows-add-printer.ps1 -Server 192.168.1.10 -Printer Teachers_1 -PrinterIP 192.168.1.51

   Mac:

       sudo ./client-setup/macos-add-printer.sh 192.168.1.10 Teachers_1 192.168.1.51

5. Print a test page and sign in. The computer should show as **Running** on the web page:

   ![Computers and printers page listing three computers, three printers and the storage in use](images/computers.png)

## Many computers

Install silently and put the setup file in place. The app then connects by itself. Add
`"location": "Dublin office"` to the file to fill in the location.

| | Silent install | Setup file goes to |
|---|---|---|
| Windows | `PrintGuard-x.y.z.exe /S` | `C:\ProgramData\PrintGuard\printguard-setup.json` |
| Mac | `sudo installer -pkg PrintGuard-x.y.z.pkg -target /` | `/Library/Application Support/PrintGuard/printguard-setup.json` |

The setup file contains the key that connects computers. Do not email it to staff.

## Security warnings on install

The installers are not signed yet, so Windows shows *Windows protected your PC* (More info, Run anyway) and macOS
needs System Settings > Privacy & Security > Open Anyway. To remove the warnings, buy a Windows code-signing
certificate and join the Apple Developer Program.
