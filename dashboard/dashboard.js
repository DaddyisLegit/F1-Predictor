/**
 * F1 Race Predictor Dashboard — Vue 3 frontend
 * Clean data-driven UI with F1 theming
 * Works both as a local file (file://) and via HTTP server
 */

const { createApp, ref, computed, onMounted } = Vue;

const app = {
    setup() {
        // ---- dashboard state --------------------------------------------
        const isDemo = ref(false);
        const eventName = ref('Next Grand Prix');
        const eventYear = ref('');
        const mode = ref('before_qualifying');
        const predictions = ref([]);
        const driverStandings = ref([]);
        const teamStandings = ref([]);
        const backtestSummary = ref(null);
        const generatedAt = ref('');
        const images = ref({});

        // ---- computed ---------------------------------------------------
        const currentEvent = computed(() =>
            `${eventName.value}${eventYear.value ? ' ' + eventYear.value : ''}`);
        const modeText = computed(() =>
            mode.value === 'before_qualifying'
                ? 'Pre-qualifying forecast (form, car strength, track history)'
                : 'Post-qualifying forecast (grid + quali pace included)');
        const lastUpdated = computed(() =>
            generatedAt.value
                ? new Date(generatedAt.value).toLocaleString(undefined, {
                      weekday: 'short', year: 'numeric', month: 'short',
                      day: 'numeric', hour: '2-digit', minute: '2-digit'
                  })
                : new Date().toLocaleDateString());

        // ---- helpers ----------------------------------------------------
        const positionClass = (n) =>
            n === 1 ? 'gold-badge' : n === 2 ? 'silver-badge' : n === 3 ? 'bronze-badge' : '';

        const acronym = (team) =>
            String(team || '').split(/\s+/).map(w => w[0]).join('').toUpperCase();

        const pct = (v) => (typeof v === 'number' && v > 0 ? (v * 100).toFixed(0) + '%' : '—');
        const num = (v, d = 2) => (typeof v === 'number' && v > 0 ? v.toFixed(d) : '—');

        // ---- data functions ----------------------------------------------
        const populateData = (data) => {
            eventName.value = data.event?.name || 'Next Grand Prix';
            eventYear.value = data.event?.year ? String(data.event.year) : '';
            mode.value = data.mode || 'before_qualifying';
            isDemo.value = !!data.isDemo;
            predictions.value = data.predictions || [];
            driverStandings.value = data.driverStandings || [];
            teamStandings.value = data.teamStandings || [];
            backtestSummary.value = data.backtestSummary || null;
            generatedAt.value = data.generatedAt || '';
        };

        const populateImages = () => {
            const imgNames = ['win_probabilities','track_history','points_progression',
                'recent_form','team_strength','backtest_accuracy','calibration',
                'feature_importance','standings_drivers','standings_teams'];
            for (const name of imgNames) {
                images.value[name] = 'images/' + name + '.png';
            }
        };

        const loadFromFetch = async () => {
            // Works over HTTP; browsers on file:// usually allow same-directory fetch too,
            // and if it fails we fall back to demo data so the page is never stuck.
            const paths = ['data/dashboard_data.json', 'dashboard/data/dashboard_data.json'];
            for (const path of paths) {
                try {
                    const res = await fetch(path, { cache: 'no-store' });
                    if (res.ok) return await res.json();
                } catch (e) { /* try next path */ }
            }
            return null;
        };

        const loadDemoData = () => ({
            event: { name: 'Demo Championship', year: 2026 },
            mode: 'before_qualifying',
            predictions: [
                { driver_name: 'Max Verstappen', team: 'Red Bull Racing', grid: null, p_win: 0.37, p_podium: 0.52, team_color: '#0600EF' },
                { driver_name: 'Sergio Perez', team: 'Red Bull Racing', grid: null, p_win: 0.25, p_podium: 0.35, team_color: '#0600EF' },
                { driver_name: 'Charles Leclerc', team: 'Ferrari', grid: null, p_win: 0.15, p_podium: 0.25, team_color: '#DC143C' },
                { driver_name: 'Carlos Sainz', team: 'Ferrari', grid: null, p_win: 0.12, p_podium: 0.20, team_color: '#DC143C' },
                { driver_name: 'Lewis Hamilton', team: 'Mercedes', grid: null, p_win: 0.06, p_podium: 0.10, team_color: '#00A19C' }
            ],
            driverStandings: [
                { driver_name: 'Max Verstappen', team: 'Red Bull Racing', pts: 320, wins: 4, team_color: '#0600EF' },
                { driver_name: 'Charles Leclerc', team: 'Ferrari', pts: 280, wins: 2, team_color: '#DC143C' },
                { driver_name: 'Sergio Perez', team: 'Red Bull Racing', pts: 210, wins: 1, team_color: '#0600EF' }
            ],
            teamStandings: [
                { name: 'Red Bull Racing', pts: 530, wins: 5, color: '#0600EF' },
                { name: 'Ferrari', pts: 475, wins: 3, color: '#DC143C' },
                { name: 'Mercedes', pts: 165, wins: 1, color: '#00A19C' }
            ],
            backtestSummary: {
                top1_full: 0.65,
                top1_preq: 0.55,
                top1_pole: 0.60,
                logloss_full: 0.75,
                logloss_uniform: 3.01
            },
            generatedAt: new Date().toISOString()
        });

        const refreshData = async () => {
            let data = null;
            try {
                data = await loadFromFetch();
            } catch (e) {
                console.error('Error loading dashboard data:', e);
            }

            if (data) {
                populateData(data);
            } else {
                populateData(loadDemoData());
            }
            populateImages();
        };

        onMounted(() => {
            // Load data immediately on mount
            refreshData();
        });

        return {
            // dashboard
            isDemo, currentEvent, modeText, lastUpdated, mode,
            predictions, driverStandings, teamStandings, backtestSummary, generatedAt, images,
            positionClass, acronym, pct, num, refreshData
        };
    }
};

createApp(app).mount('#app');