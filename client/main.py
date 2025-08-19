import os
import json
import time
import requests
import psutil
import schedule
import platform
import subprocess
import threading
from datetime import datetime

class SystemMonitor:
    def __init__(self):
        self.system = platform.system().lower()
        self.machine_id = self.get_machine_id()
        self.api_url = os.getenv('API_URL', 'http://localhost:5000/api/report')
        self.last_state = {}
        
    def get_machine_id(self):
        """Get unique machine identifier cross-platform"""
        try:
            if self.system == 'windows':
                result = subprocess.run(['wmic', 'csproduct', 'get', 'UUID'], 
                                      capture_output=True, text=True)
                return result.stdout.strip().split('\n')[1].strip()
            elif self.system == 'darwin':  # macOS
                result = subprocess.run(['system_profiler', 'SPHardwareDataType'], 
                                      capture_output=True, text=True)
                for line in result.stdout.split('\n'):
                    if 'Hardware UUID' in line:
                        return line.split(':')[1].strip()
            else:  # Linux
                with open('/etc/machine-id', 'r') as f:
                    return f.read().strip()
        except:
            return f"{self.system}-{hash(platform.node())}"
    
    def check_disk_encryption(self):
        """Check disk encryption status"""
        try:
            if self.system == 'windows':
                result = subprocess.run(['manage-bde', '-status', 'C:'], 
                                      capture_output=True, text=True, shell=True)
                encrypted = "Protection On" in result.stdout
            elif self.system == 'darwin':
                result = subprocess.run(['fdesetup', 'status'], 
                                      capture_output=True, text=True)
                encrypted = "FileVault is On" in result.stdout
            else:  # Linux
                result = subprocess.run(['lsblk', '-f'], capture_output=True, text=True)
                encrypted = 'crypto_LUKS' in result.stdout
            
            return {"status": "encrypted" if encrypted else "unencrypted"}
        except:
            return {"status": "unknown"}
    
    def check_os_updates(self):
        """Check OS update status"""
        try:
            if self.system == 'windows':
                ps_cmd = """
                $Session = New-Object -ComObject Microsoft.Update.Session
                $Searcher = $Session.CreateupdateSearcher()
                $Updates = $Searcher.Search("IsHidden=0 and IsInstalled=0")
                $Updates.Updates.Count
                """
                result = subprocess.run(['powershell', '-Command', ps_cmd], 
                                      capture_output=True, text=True)
                pending = int(result.stdout.strip() or 0)
            elif self.system == 'darwin':
                result = subprocess.run(['softwareupdate', '-l'], 
                                      capture_output=True, text=True)
                pending = len([l for l in result.stdout.split('\n') if '*' in l])
            else:  # Linux (apt-based)
                subprocess.run(['apt', 'update'], capture_output=True)
                result = subprocess.run(['apt', 'list', '--upgradable'], 
                                      capture_output=True, text=True)
                pending = max(0, len(result.stdout.split('\n')) - 2)
            
            return {
                "status": "current" if pending == 0 else "outdated",
                "pending_updates": pending
            }
        except:
            return {"status": "unknown", "pending_updates": 0}
    
    def check_antivirus(self):
        """Check antivirus status"""
        try:
            if self.system == 'windows':
                result = subprocess.run(['powershell', '-Command',
                    'Get-MpComputerStatus | Select-Object AntivirusEnabled'], 
                    capture_output=True, text=True)
                active = "True" in result.stdout
            elif self.system == 'darwin':
                # Check XProtect status
                result = subprocess.run(['system_profiler', 'SPInstallHistoryDataType'], 
                                      capture_output=True, text=True)
                active = "XProtect" in result.stdout
            else:  # Linux - check common antivirus
                processes = [p.name() for p in psutil.process_iter(['name'])]
                av_processes = ['clamav', 'clamd', 'avguard', 'avgd']
                active = any(av in ' '.join(processes) for av in av_processes)
            
            return {
                "status": "active" if active else "inactive",
                "details": f"{self.system.title()} protection"
            }
        except:
            return {"status": "unknown", "details": "Unable to check"}
    
    def check_sleep_settings(self):
        """Check sleep/inactivity settings"""
        try:
            if self.system == 'windows':
                result = subprocess.run(['powercfg', '/query', 'SCHEME_CURRENT', 
                    'SUB_SLEEP', 'STANDBYIDLE'], capture_output=True, text=True)
                for line in result.stdout.split('\n'):
                    if 'Current AC Power Setting Index:' in line:
                        timeout_seconds = int(line.split(':')[1].strip(), 16)
                        timeout_minutes = timeout_seconds / 60
                        break
            elif self.system == 'darwin':
                result = subprocess.run(['pmset', '-g'], capture_output=True, text=True)
                for line in result.stdout.split('\n'):
                    if 'sleep' in line:
                        timeout_minutes = int(line.split()[1])
                        break
            else:  # Linux
                # Check GNOME/KDE power settings
                result = subprocess.run(['gsettings', 'get', 
                    'org.gnome.desktop.session', 'idle-delay'], 
                    capture_output=True, text=True)
                timeout_minutes = int(result.stdout.strip().split()[1]) / 60
            
            status = "compliant" if timeout_minutes <= 10 else "non_compliant"
            return {"status": status, "timeout_minutes": timeout_minutes}
        except:
            return {"status": "unknown", "timeout_minutes": 0}
    
    def collect_system_data(self):
        """Collect all system data"""
        return {
            "machine_id": self.machine_id,
            "timestamp": datetime.now().isoformat(),
            "os": f"{platform.system()} {platform.release()}",
            "hostname": platform.node(),
            "checks": {
                "disk_encryption": self.check_disk_encryption(),
                "os_updates": self.check_os_updates(),
                "antivirus": self.check_antivirus(),
                "sleep_settings": self.check_sleep_settings()
            }
        }
    
    def send_data(self, data):
        """Send data to backend"""
        try:
            response = requests.post(self.api_url, json=data, timeout=10)
            if response.status_code == 200:
                print(f"✓ Data sent at {data['timestamp']}")
            else:
                print(f"✗ Failed: {response.status_code}")
        except Exception as e:
            print(f"✗ Error: {e}")
    
    def check_and_report(self):
        """Check system and report changes"""
        data = self.collect_system_data()
        current_state = data["checks"]
        
        if current_state != self.last_state:
            self.send_data(data)
            self.last_state = current_state
        else:
            print(f"- No changes at {data['timestamp']}")
    
    def run_daemon(self):
        """Run background monitoring daemon"""
        print(f"🖥️  Starting monitor for {self.machine_id} ({self.system})")
        
        # Schedule every 15 minutes
        schedule.every(15).minutes.do(self.check_and_report)
        
        # Initial check
        self.check_and_report()
        
        while True:
            schedule.run_pending()
            time.sleep(60)

if __name__ == "__main__":
    monitor = SystemMonitor()
    monitor.run_daemon()