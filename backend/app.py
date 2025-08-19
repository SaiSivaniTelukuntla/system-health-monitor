from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import json
import os
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app)

DB_FILE = 'systems.db'

def init_db():
    """Initialize SQLite database"""
    conn = sqlite3.connect(DB_FILE)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS systems (
            machine_id TEXT PRIMARY KEY,
            hostname TEXT,
            os TEXT,
            last_update TEXT,
            checks TEXT,
            status TEXT
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            machine_id TEXT,
            timestamp TEXT,
            checks TEXT,
            FOREIGN KEY (machine_id) REFERENCES systems (machine_id)
        )
    ''')
    conn.commit()
    conn.close()

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/api/report', methods=['POST'])
def receive_report():
    """Receive system health report"""
    try:
        data = request.get_json()
        machine_id = data['machine_id']
        
        # Calculate system status
        checks = data['checks']
        issues = []
        
        if checks['disk_encryption']['status'] != 'encrypted':
            issues.append('Disk encryption disabled')
        if checks['os_updates']['status'] == 'outdated':
            issues.append(f"{checks['os_updates']['pending_updates']} pending updates")
        if checks['antivirus']['status'] != 'active':
            issues.append('Antivirus inactive')
        if checks['sleep_settings']['status'] != 'compliant':
            issues.append('Sleep timeout > 10 min')
        
        status = 'healthy' if not issues else 'issues'
        
        conn = get_db()
        
        # Update or insert system
        conn.execute('''
            INSERT OR REPLACE INTO systems 
            (machine_id, hostname, os, last_update, checks, status)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (machine_id, data.get('hostname', ''), data['os'], 
              data['timestamp'], json.dumps(checks), status))
        
        # Add to history
        conn.execute('''
            INSERT INTO history (machine_id, timestamp, checks)
            VALUES (?, ?, ?)
        ''', (machine_id, data['timestamp'], json.dumps(checks)))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'status': 'success',
            'system_status': status,
            'issues_found': len(issues)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/api/systems', methods=['GET'])
def get_systems():
    """Get all systems with current status"""
    try:
        conn = get_db()
        rows = conn.execute('''
            SELECT machine_id, hostname, os, last_update, checks, status
            FROM systems ORDER BY last_update DESC
        ''').fetchall()
        
        systems = []
        for row in rows:
            checks = json.loads(row['checks'])
            
            # Calculate issues
            issues = []
            if checks['disk_encryption']['status'] != 'encrypted':
                issues.append('Encryption disabled')
            if checks['os_updates']['status'] == 'outdated':
                issues.append(f"{checks['os_updates']['pending_updates']} updates pending")
            if checks['antivirus']['status'] != 'active':
                issues.append('Antivirus inactive')
            if checks['sleep_settings']['status'] != 'compliant':
                issues.append('Sleep > 10min')
            
            systems.append({
                'machine_id': row['machine_id'],
                'hostname': row['hostname'],
                'os': row['os'],
                'last_update': row['last_update'],
                'status': row['status'],
                'checks': checks,
                'issues': issues
            })
        
        conn.close()
        return jsonify(systems)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get system statistics"""
    try:
        conn = get_db()
        
        # Overall stats
        total = conn.execute('SELECT COUNT(*) FROM systems').fetchone()[0]
        healthy = conn.execute("SELECT COUNT(*) FROM systems WHERE status = 'healthy'").fetchone()[0]
        issues = total - healthy
        
        # Recent activity (last 24 hours)
        yesterday = (datetime.now() - timedelta(days=1)).isoformat()
        recent = conn.execute(
            'SELECT COUNT(*) FROM systems WHERE last_update > ?', (yesterday,)
        ).fetchone()[0]
        
        conn.close()
        
        return jsonify({
            'total_systems': total,
            'healthy_systems': healthy,
            'systems_with_issues': issues,
            'recent_checkins': recent
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export', methods=['GET'])
def export_csv():
    """Export systems data as CSV"""
    try:
        conn = get_db()
        rows = conn.execute('''
            SELECT machine_id, hostname, os, last_update, checks, status
            FROM systems ORDER BY machine_id
        ''').fetchall()
        
        csv_lines = ['Machine ID,Hostname,OS,Last Update,Status,Disk Encryption,OS Updates,Antivirus,Sleep Settings,Issues Count']
        
        for row in rows:
            checks = json.loads(row['checks'])
            issues_count = len([
                c for c in checks.values() 
                if c.get('status') not in ['encrypted', 'current', 'active', 'compliant']
            ])
            
            line = f"{row['machine_id']},{row['hostname']},{row['os']},{row['last_update']},{row['status']}," \
                   f"{checks['disk_encryption']['status']},{checks['os_updates']['status']}," \
                   f"{checks['antivirus']['status']},{checks['sleep_settings']['status']},{issues_count}"
            csv_lines.append(line)
        
        conn.close()
        
        return '\n'.join(csv_lines), 200, {
            'Content-Type': 'text/csv',
            'Content-Disposition': 'attachment; filename=system_health_report.csv'
        }
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=False)