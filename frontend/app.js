class HealthMonitor {
    constructor() {
        this.apiUrl = 'http://localhost:5000/api';
        this.systems = [];
        this.init();
    }

    async init() {
        await this.loadData();
        this.setupEventListeners();
        setInterval(() => this.loadData(), 30000); // Auto-refresh every 30s
    }

    setupEventListeners() {
        document.getElementById('refreshBtn').addEventListener('click', () => this.loadData());
        document.getElementById('exportBtn').addEventListener('click', () => this.exportData());
        document.getElementById('osFilter').addEventListener('change', () => this.filterSystems());
        document.getElementById('statusFilter').addEventListener('change', () => this.filterSystems());
    }

    async loadData() {
        try {
            const [systems, stats] = await Promise.all([
                fetch(`${this.apiUrl}/systems`).then(r => r.json()),
                fetch(`${this.apiUrl}/stats`).then(r => r.json())
            ]);
            
            this.systems = systems;
            this.updateStats(stats);
            this.renderSystems();
            this.updateFilters();
        } catch (error) {
            console.error('Failed to load data:', error);
        }
    }

    updateStats(stats) {
        document.getElementById('totalSystems').textContent = stats.total_systems;
        document.getElementById('healthySystems').textContent = stats.healthy_systems;
        document.getElementById('issuesSystems').textContent = stats.systems_with_issues;
        document.getElementById('recentCheckins').textContent = stats.recent_checkins;
    }

    renderSystems() {
        const grid = document.getElementById('systemsGrid');
        grid.innerHTML = '';

        this.systems.forEach(system => {
            const card = document.createElement('div');
            card.className = `system-card ${system.status}`;
            
            const lastUpdate = new Date(system.last_update).toLocaleString();
            
            card.innerHTML = `
                <div class="system-header">
                    <h3>${system.hostname || system.machine_id.substring(0, 12)}</h3>
                    <span class="status-badge ${system.status}">${system.status}</span>
                </div>
                
                <div class="system-info">
                    <p><strong>OS:</strong> ${system.os}</p>
                    <p><strong>Last Check:</strong> ${lastUpdate}</p>
                </div>
                
                <div class="checks-grid">
                    ${Object.entries(system.checks).map(([key, check]) => `
                        <div class="check-item">
                            <span>${key.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase())}</span>
                            <span class="check-status ${this.getStatusClass(check.status)}">${check.status}</span>
                        </div>
                    `).join('')}
                </div>
                
                ${system.issues.length > 0 ? `
                    <div class="issues-list">
                        <h4>⚠️ Issues Found</h4>
                        <ul>${system.issues.map(issue => `<li>${issue}</li>`).join('')}</ul>
                    </div>
                ` : ''}
            `;
            
            grid.appendChild(card);
        });
    }

    getStatusClass(status) {
        const goodStatuses = ['encrypted', 'current', 'active', 'compliant'];
        if (goodStatuses.includes(status)) return 'good';
        if (status === 'unknown') return 'unknown';
        return 'bad';
    }

    updateFilters() {
        const osSet = new Set(this.systems.map(s => s.os));
        const osFilter = document.getElementById('osFilter');
        osFilter.innerHTML = '<option value="">All OS</option>';
        osSet.forEach(os => {
            const option = document.createElement('option');
            option.value = os;
            option.textContent = os;
            osFilter.appendChild(option);
        });
    }

    filterSystems() {
        const osFilter = document.getElementById('osFilter').value;
        const statusFilter = document.getElementById('statusFilter').value;
        
        const cards = document.querySelectorAll('.system-card');
        cards.forEach((card, index) => {
            const system = this.systems[index];
            const showOs = !osFilter || system.os === osFilter;
            const showStatus = !statusFilter || system.status === statusFilter;
            
            card.style.display = showOs && showStatus ? 'block' : 'none';
        });
    }

    async exportData() {
        try {
            const response = await fetch(`${this.apiUrl}/export`);
            const csv = await response.text();
            
            const blob = new Blob([csv], { type: 'text/csv' });
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `system_health_${new Date().toISOString().split('T')[0]}.csv`;
            a.click();
            window.URL.revokeObjectURL(url);
        } catch (error) {
            console.error('Export failed:', error);
            alert('Export failed. Please try again.');
        }
    }
}

document.addEventListener('DOMContentLoaded', () => new HealthMonitor());