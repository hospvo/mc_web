// Propojení událostí panelu s maskotem (static/js/mascot.js)
import { eventBus, EVENTS } from '../core/event-bus.js';
import { statusManager } from './status.js';

// Tento řádek vypíše Minecraft server, až když se k němu dá připojit
const READY_LINE = /^.*Done \([\d.,]+s\)!.*$/gm;

class MascotBridge {
    constructor() {
        this.starting = false;
        this.lastReadyLine = null;
    }

    /**
     * Napojí maskota na události, musí se volat před inicializací ostatních modulů
     */
    init() {
        if (!window.mascot) return;

        eventBus.on(EVENTS.SERVER_STARTED, () => this.handleStart());
        eventBus.on(EVENTS.SERVER_RESTARTED, () => this.handleStart());
        eventBus.on(EVENTS.SERVER_STOPPED, () => this.setState('offline'));
        eventBus.on(EVENTS.SERVER_STATUS_UPDATED, (data) => this.handleStatus(data));
        eventBus.on(EVENTS.SERVER_LOGS_UPDATED, (text) => this.handleLogs(text));
        eventBus.on(EVENTS.NOTIFICATION_SHOW, ({ type }) => {
            if (type === 'error') {
                window.mascot.showError('Něco se nepovedlo. Zkusím najít šroubovák.');
            }
        });
    }

    setState(state) {
        this.starting = state === 'starting';
        window.mascot.setServer(state);
    }

    handleStart() {
        this.setState('starting');
    }

    /**
     * @param {Object} data - odpověď /api/server/status
     */
    handleStatus(data) {
        // Během startu, vypínání a restartu rozhodují události, ne průběžný stav
        if (statusManager.actionInProgress) return;

        if (data.status !== 'running') {
            const crashed = this.starting;
            this.setState('offline');
            if (crashed) {
                window.mascot.showError('Server při startu skončil. Důvod bude v konzoli.');
            }
        } else if (!this.starting || data.players > 0) {
            this.setState('online');
        }
    }

    /**
     * @param {string} text - aktuální obsah konzole
     */
    handleLogs(text) {
        const readyLine = text.match(READY_LINE)?.pop() ?? null;

        // Konzole může ještě chvíli ukazovat výpis z minulého běhu
        if (this.starting && readyLine && readyLine !== this.lastReadyLine) {
            this.setState('online');
        }
        this.lastReadyLine = readyLine;
    }
}

// Export singleton instance
export const mascotBridge = new MascotBridge();
