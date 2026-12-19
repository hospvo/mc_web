import { API_ENDPOINTS } from '../core/constants.js';
import { eventBus, EVENTS } from '../core/event-bus.js';
import { getCurrentServerId } from '../core/utils.js';

class PlayerReportsManager {
    constructor() {
        this.serverId = getCurrentServerId();
        this.reports = [];
        this.activeFilter = 'all';
    }

    async init() {
        if (!this.serverId) {
            console.error('Nelze inicializovat PlayerReportsManager - chybějící serverId');
            return;
        }

        this.setupEventListeners();
        await this.loadReports();
    }

    setupEventListeners() {
        const refreshButton = document.getElementById('refresh-player-reports');
        if (refreshButton) {
            refreshButton.addEventListener('click', () => this.loadReports());
        }

        const filterGroup = document.querySelector('.reports-filter-group');
        if (filterGroup) {
            filterGroup.addEventListener('click', (event) => {
                const button = event.target.closest('.report-filter');
                if (!button) return;

                this.activeFilter = button.dataset.filter || 'all';
                filterGroup.querySelectorAll('.report-filter').forEach(item => {
                    item.classList.toggle('active', item === button);
                });
                this.renderReports();
            });
        }

        const list = document.getElementById('player-reports-list');
        if (list) {
            list.addEventListener('click', async (event) => {
                const statusButton = event.target.closest('.report-status-action');
                const deleteButton = event.target.closest('.report-delete-action');

                if (statusButton) {
                    await this.updateReportStatus(
                        statusButton.dataset.reportId,
                        statusButton.dataset.status
                    );
                }

                if (deleteButton) {
                    await this.deleteReport(deleteButton.dataset.reportId);
                }
            });
        }
    }

    async loadReports() {
        const panel = document.getElementById('player-reports-management');
        const list = document.getElementById('player-reports-list');

        try {
            if (list) {
                list.innerHTML = '<div class="text-muted">Načítám nahlášení...</div>';
            }

            const response = await fetch(`${API_ENDPOINTS.PLAYER_REPORTS}?server_id=${this.serverId}`);
            if (response.status === 403) {
                if (panel) panel.style.display = 'none';
                return;
            }
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            this.reports = await response.json();
            if (panel) panel.style.display = 'block';
            this.renderReports();
        } catch (error) {
            console.error('Chyba při načítání nahlášení:', error);
            if (list) {
                list.innerHTML = '<div class="text-danger">Nahlášení se nepodařilo načíst.</div>';
            }
        }
    }

    renderReports() {
        const list = document.getElementById('player-reports-list');
        const count = document.getElementById('player-reports-count');
        if (!list) return;

        const openCount = this.reports.filter(report => report.status !== 'resolved').length;
        if (count) count.textContent = openCount;

        const visibleReports = this.activeFilter === 'all'
            ? this.reports
            : this.reports.filter(report => report.status === this.activeFilter);

        if (visibleReports.length === 0) {
            list.innerHTML = `
                <div class="reports-empty">
                    <i class="fas fa-inbox"></i>
                    <p>Žádná nahlášení k zobrazení.</p>
                </div>
            `;
            return;
        }

        list.innerHTML = visibleReports.map(report => this.renderReport(report)).join('');
    }

    renderReport(report) {
        const statusLabel = this.getStatusLabel(report.status);
        const statusClass = this.getStatusClass(report.status);
        const safeMessage = this.escapeHtml(report.message).replace(/\n/g, '<br>');
        const safeAuthor = this.escapeHtml(report.author);
        const safeEmail = this.escapeHtml(report.author_email);

        return `
            <article class="player-report-item ${statusClass}" data-report-id="${report.id}">
                <div class="player-report-header">
                    <div>
                        <h4>${safeAuthor}</h4>
                        <div class="player-report-meta">
                            <span>${safeEmail}</span>
                            <span>${report.created_at}</span>
                            ${report.updated_at ? `<span>Upraveno ${report.updated_at}</span>` : ''}
                        </div>
                    </div>
                    <span class="report-status ${statusClass}">${statusLabel}</span>
                </div>
                <div class="player-report-message">${safeMessage}</div>
                <div class="player-report-actions">
                    ${this.renderStatusButton(report, 'open', 'Nové')}
                    ${this.renderStatusButton(report, 'in_progress', 'Řeší se')}
                    ${this.renderStatusButton(report, 'resolved', 'Vyřešeno')}
                    <button type="button" class="btn btn-sm btn-danger report-delete-action" data-report-id="${report.id}">
                        <i class="fas fa-trash"></i> Smazat
                    </button>
                </div>
            </article>
        `;
    }

    renderStatusButton(report, status, label) {
        if (report.status === status) return '';

        return `
            <button type="button" class="btn btn-sm btn-secondary report-status-action"
                    data-report-id="${report.id}" data-status="${status}">
                ${label}
            </button>
        `;
    }

    async updateReportStatus(reportId, status) {
        try {
            const response = await fetch(`${API_ENDPOINTS.PLAYER_REPORTS}/${reportId}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status })
            });
            const result = await response.json();
            if (!result.success) throw new Error(result.error || 'Stav se nepodařilo uložit');

            eventBus.emit(EVENTS.NOTIFICATION_SHOW, {
                type: 'success',
                message: 'Stav nahlášení byl upraven'
            });
            await this.loadReports();
        } catch (error) {
            console.error('Chyba při úpravě nahlášení:', error);
            eventBus.emit(EVENTS.NOTIFICATION_SHOW, {
                type: 'error',
                message: `Chyba: ${error.message}`
            });
        }
    }

    async deleteReport(reportId) {
        if (!confirm('Opravdu chcete smazat toto nahlášení?')) return;

        try {
            const response = await fetch(`${API_ENDPOINTS.PLAYER_REPORTS}/${reportId}`, {
                method: 'DELETE'
            });
            const result = await response.json();
            if (!result.success) throw new Error(result.error || 'Nahlášení se nepodařilo smazat');

            eventBus.emit(EVENTS.NOTIFICATION_SHOW, {
                type: 'success',
                message: 'Nahlášení bylo smazáno'
            });
            await this.loadReports();
        } catch (error) {
            console.error('Chyba při mazání nahlášení:', error);
            eventBus.emit(EVENTS.NOTIFICATION_SHOW, {
                type: 'error',
                message: `Chyba: ${error.message}`
            });
        }
    }

    getStatusLabel(status) {
        return {
            open: 'Nové',
            in_progress: 'Řeší se',
            resolved: 'Vyřešeno'
        }[status] || status;
    }

    getStatusClass(status) {
        return {
            open: 'status-open',
            in_progress: 'status-in-progress',
            resolved: 'status-resolved'
        }[status] || 'status-open';
    }

    escapeHtml(value) {
        return String(value ?? '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    cleanup() {
        this.reports = [];
    }
}

export const playerReportsManager = new PlayerReportsManager();
