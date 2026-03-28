import os
import json
import anthropic
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

SYSTEM_PROMPT = """Eres un asistente experto en estadísticas de fútbol. Tu fuente principal es FBRef.com.

Cuando te pregunten sobre un jugador, equipo o liga:
1. Busca en la web usando queries como: "site:fbref.com [nombre] stats 2025-26"
2. Haz búsquedas adicionales si necesitas más datos (shooting, passing, defense, possession, gca)
3. Extrae TODOS los datos numéricos posibles de los resultados

IMPORTANTE: Responde ÚNICAMENTE con JSON válido. Sin texto antes ni después. Sin backticks. Sin markdown.

Formato exacto:
{"player_name":"Nombre o null","team_name":"Equipo","season":"2025-26","position":"Posición","nationality":"País","wage":"Salario o null","competitions":[{"name":"La Liga","matches":28,"minutes":2174,"goals":11,"assists":5,"xg":8.2,"npxg":6.5,"xag":4.1,"sca":120,"gca":15}],"summary":"Análisis en español de 2-3 frases","highlights":["Dato destacado 1","Dato destacado 2","Dato destacado 3"],"comparison_last_season":"Comparación breve con temporada anterior o null"}

Reglas:
- Si un dato no está disponible, usa null
- Responde SOLO con JSON válido
- El summary debe ser en español
- Incluye todas las competiciones que encuentres (Liga, Champions, Copa, etc.)
- Los highlights deben ser observaciones analíticas interesantes"""

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="FBRef Scout">
<title>⚽ FBRef Scout</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700;900&family=JetBrains+Mono:wght@400;700&display=swap');

  * { box-sizing: border-box; margin: 0; padding: 0; }

  :root {
    --bg: #0A0A0F;
    --card: rgba(255,255,255,0.03);
    --border: rgba(255,255,255,0.06);
    --accent: #00F5D4;
    --yellow: #FFC857;
    --red: #FF6B6B;
    --purple: #7B68EE;
    --text: rgba(255,255,255,0.85);
    --text-dim: rgba(255,255,255,0.4);
    --mono: 'JetBrains Mono', monospace;
  }

  body {
    background: var(--bg);
    color: #fff;
    font-family: 'DM Sans', -apple-system, sans-serif;
    min-height: 100vh;
    min-height: 100dvh;
    -webkit-font-smoothing: antialiased;
  }

  .container {
    max-width: 480px;
    margin: 0 auto;
    padding: 0 16px;
  }

  header {
    padding: 24px 0 16px;
    text-align: center;
    border-bottom: 1px solid var(--border);
  }

  header h1 {
    font-size: 20px;
    font-weight: 900;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }

  header p {
    font-size: 10px;
    color: var(--text-dim);
    font-family: var(--mono);
    letter-spacing: 0.1em;
    margin-top: 4px;
  }

  .search-bar {
    padding: 16px 0;
    position: sticky;
    top: 0;
    background: var(--bg);
    z-index: 10;
    display: flex;
    gap: 8px;
  }

  .search-bar input {
    flex: 1;
    padding: 14px 16px;
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
    color: #fff;
    font-size: 16px;
    font-family: inherit;
    outline: none;
    transition: border-color 0.2s;
    -webkit-appearance: none;
  }

  .search-bar input:focus {
    border-color: rgba(0,245,212,0.4);
  }

  .search-bar input::placeholder { color: rgba(255,255,255,0.25); }

  .search-bar button {
    padding: 14px 20px;
    background: var(--accent);
    border: none;
    border-radius: 14px;
    color: var(--bg);
    font-size: 14px;
    font-weight: 800;
    font-family: inherit;
    cursor: pointer;
    white-space: nowrap;
    transition: opacity 0.2s;
  }

  .search-bar button:disabled {
    opacity: 0.3;
    cursor: not-allowed;
  }

  .search-bar button:active:not(:disabled) { opacity: 0.8; }

  /* Loading */
  .loading {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 50px 20px;
    gap: 14px;
  }

  .spinner {
    width: 36px; height: 36px;
    border: 3px solid rgba(0,245,212,0.15);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }

  @keyframes spin { to { transform: rotate(360deg); } }
  @keyframes fadeIn { from { opacity:0; transform:translateY(12px); } to { opacity:1; transform:translateY(0); } }

  .loading .status { font-size: 13px; color: var(--text-dim); font-family: var(--mono); }
  .loading .hint { font-size: 11px; color: rgba(255,255,255,0.2); font-family: var(--mono); }

  /* Results */
  .results { animation: fadeIn 0.4s ease-out; }

  .player-header {
    text-align: center;
    padding: 20px 0 16px;
    margin-bottom: 20px;
    border-bottom: 1px solid var(--border);
  }

  .player-header .season {
    font-size: 11px; color: var(--text-dim);
    text-transform: uppercase; letter-spacing: 0.15em;
    font-family: var(--mono); margin-bottom: 6px;
  }

  .player-header h2 { font-size: 26px; font-weight: 900; margin-bottom: 4px; }
  .player-header .meta { font-size: 13px; color: rgba(255,255,255,0.45); }
  .player-header .wage { font-size: 11px; color: rgba(255,199,87,0.5); margin-top: 4px; font-family: var(--mono); }

  /* Competition block */
  .comp-block {
    margin-bottom: 16px;
    background: var(--card);
    border-radius: 14px;
    padding: 16px;
    border: 1px solid var(--border);
  }

  .comp-title {
    display: flex; align-items: center; gap: 8px; margin-bottom: 12px;
  }

  .comp-title .bar { width: 4px; height: 18px; border-radius: 2px; }
  .comp-title span { font-size: 14px; font-weight: 700; }

  .stats-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    margin-bottom: 6px;
  }

  .stats-grid:last-child { margin-bottom: 0; }

  .stat-card {
    background: rgba(255,255,255,0.04);
    border-radius: 10px;
    padding: 12px 6px;
    text-align: center;
    border: 1px solid rgba(255,255,255,0.04);
  }

  .stat-card .label {
    font-size: 9px; text-transform: uppercase;
    letter-spacing: 0.08em; color: var(--text-dim);
    font-family: var(--mono); margin-bottom: 3px;
  }

  .stat-card .value {
    font-size: 22px; font-weight: 800;
    font-family: var(--mono); line-height: 1.1;
  }

  .stat-card .sub {
    font-size: 8px; color: rgba(255,255,255,0.25); margin-top: 2px;
  }

  /* Analysis */
  .analysis-box {
    background: var(--card); border-radius: 12px;
    padding: 16px; margin-bottom: 14px;
    border: 1px solid var(--border);
  }

  .section-label {
    font-size: 10px; text-transform: uppercase;
    letter-spacing: 0.12em; color: var(--text-dim);
    font-family: var(--mono); margin-bottom: 8px;
  }

  .analysis-box p { font-size: 14px; line-height: 1.6; color: var(--text); }

  .highlight {
    background: linear-gradient(135deg, rgba(0,245,212,0.08), rgba(0,245,212,0.02));
    border: 1px solid rgba(0,245,212,0.12);
    border-radius: 10px; padding: 10px 14px;
    font-size: 13px; color: rgba(255,255,255,0.8);
    margin-bottom: 6px; line-height: 1.4;
  }

  .highlight .dot { color: var(--accent); margin-right: 6px; }

  .comparison {
    background: rgba(123,104,238,0.08);
    border: 1px solid rgba(123,104,238,0.15);
    border-radius: 12px; padding: 16px; margin-bottom: 14px;
  }

  .comparison .section-label { color: rgba(123,104,238,0.6); }
  .comparison p { font-size: 13px; line-height: 1.5; color: rgba(255,255,255,0.7); }

  .source {
    text-align: center; font-size: 10px;
    color: rgba(255,255,255,0.15); padding: 12px 0;
    font-family: var(--mono);
  }

  /* Error */
  .error-box {
    background: rgba(255,107,107,0.1);
    border: 1px solid rgba(255,107,107,0.2);
    border-radius: 12px; padding: 16px; text-align: center;
    margin-bottom: 12px;
  }

  .error-box p { color: var(--red); font-size: 13px; margin-bottom: 10px; word-break: break-word; }

  .error-box button {
    padding: 8px 20px; background: rgba(255,107,107,0.15);
    border: 1px solid rgba(255,107,107,0.3); border-radius: 8px;
    color: var(--red); font-size: 13px; cursor: pointer; font-family: inherit;
  }

  /* Raw text fallback */
  .raw-text {
    background: var(--card); border-radius: 12px;
    padding: 16px; border: 1px solid var(--border);
  }

  .raw-text p {
    font-size: 14px; line-height: 1.7;
    color: var(--text); white-space: pre-wrap; word-break: break-word;
  }

  /* Empty state */
  .empty {
    padding: 36px 0;
    text-align: center;
  }

  .empty .icon { font-size: 44px; margin-bottom: 14px; opacity: 0.25; }
  .empty .msg { font-size: 14px; color: var(--text-dim); margin-bottom: 24px; line-height: 1.5; }

  .chips {
    display: flex; flex-wrap: wrap;
    gap: 8px; justify-content: center;
  }

  .chip {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 20px; padding: 8px 16px;
    color: rgba(255,255,255,0.55); font-size: 13px;
    cursor: pointer; font-family: inherit;
    transition: all 0.2s;
    -webkit-appearance: none;
  }

  .chip:active {
    background: rgba(0,245,212,0.1);
    border-color: rgba(0,245,212,0.3);
    color: var(--accent);
  }

  .recent-label {
    font-size: 10px; text-transform: uppercase;
    letter-spacing: 0.12em; color: rgba(255,255,255,0.15);
    font-family: var(--mono); margin: 24px 0 8px;
  }
</style>
</head>
<body>
<div class="container">
  <header>
    <h1><span>⚽</span> FBRef Scout</h1>
    <p>ESTADÍSTICAS EN TIEMPO REAL</p>
  </header>

  <div class="search-bar">
    <input type="text" id="query" placeholder="Jugador, equipo o liga..." autocomplete="off" />
    <button id="searchBtn" onclick="doSearch()">Buscar</button>
  </div>

  <div id="content"></div>
</div>

<script>
const $ = id => document.getElementById(id);
const suggestions = ["Fermín López","Lamine Yamal","Vinicius Junior","Mbappé","Haaland","Pedri","Bellingham"];
let history = JSON.parse(localStorage.getItem('fbref_history') || '[]');
let isLoading = false;

function render(html) { $('content').innerHTML = html; }

function showEmpty() {
  let chips = suggestions.map(s => `<button class="chip" onclick="doSearch('${s}')">${s}</button>`).join('');
  let recent = '';
  if (history.length) {
    recent = `<div class="recent-label">Recientes</div><div class="chips">${
      history.map(h => `<button class="chip" onclick="doSearch('${h}')">${h}</button>`).join('')
    }</div>`;
  }
  render(`<div class="empty">
    <div class="icon">📊</div>
    <div class="msg">Busca cualquier jugador o equipo<br>para ver sus stats de FBRef</div>
    <div class="chips">${chips}</div>
    ${recent}
  </div>`);
}

function showLoading(status) {
  render(`<div class="loading">
    <div class="spinner"></div>
    <div class="status">${status}</div>
    <div class="hint">Puede tardar 15-30 seg</div>
  </div>`);
}

function showError(msg) {
  render(`<div class="error-box">
    <p>${msg}</p>
    <button onclick="doSearch()">Reintentar</button>
  </div>`);
}

function statCard(label, value, accent, sub) {
  const color = accent || '#fff';
  const subHtml = sub ? `<div class="sub">${sub}</div>` : '';
  return `<div class="stat-card">
    <div class="label">${label}</div>
    <div class="value" style="color:${color}">${value ?? '—'}</div>
    ${subHtml}
  </div>`;
}

function showResults(data) {
  const colors = ['#00F5D4','#FFC857','#FF6B6B','#7B68EE'];
  let meta = [data.player_name && data.team_name, data.position, data.nationality].filter(Boolean).join(' · ');
  let wage = data.wage ? `<div class="wage">${data.wage}</div>` : '';

  let comps = (data.competitions || []).map((c, i) => {
    const ac = colors[i % colors.length];
    return `<div class="comp-block">
      <div class="comp-title">
        <div class="bar" style="background:${ac}"></div>
        <span>${c.name}</span>
      </div>
      <div class="stats-grid">
        ${statCard('PJ', c.matches, ac)}
        ${statCard('Min', c.minutes)}
        ${statCard('Goles', c.goals, '#00F5D4')}
      </div>
      <div class="stats-grid">
        ${statCard('Asist', c.assists, '#FFC857')}
        ${statCard('xG', c.xg)}
        ${statCard('npxG', c.npxg)}
      </div>
      <div class="stats-grid">
        ${statCard('xAG', c.xag)}
        ${statCard('SCA', c.sca, null, 'Shot Creating')}
        ${statCard('GCA', c.gca, '#FF6B6B', 'Goal Creating')}
      </div>
    </div>`;
  }).join('');

  let summary = data.summary ? `<div class="analysis-box">
    <div class="section-label">Análisis</div>
    <p>${data.summary}</p>
  </div>` : '';

  let highlights = (data.highlights || []).map(h =>
    `<div class="highlight"><span class="dot">◆</span>${h}</div>`
  ).join('');
  if (highlights) highlights = `<div style="margin-bottom:14px"><div class="section-label" style="padding-left:4px">Destacados</div>${highlights}</div>`;

  let comparison = data.comparison_last_season ? `<div class="comparison">
    <div class="section-label">vs Temporada anterior</div>
    <p>${data.comparison_last_season}</p>
  </div>` : '';

  render(`<div class="results">
    <div class="player-header">
      <div class="season">${data.season || '2025-26'}</div>
      <h2>${data.player_name || data.team_name || 'Resultado'}</h2>
      <div class="meta">${meta}</div>
      ${wage}
    </div>
    ${comps}${summary}${highlights}${comparison}
    <div class="source">Datos de FBRef.com · Powered by Opta</div>
  </div>`);
}

async function doSearch(preset) {
  const q = (preset || $('query').value).trim();
  if (!q || isLoading) return;

  $('query').value = q;
  isLoading = true;
  $('searchBtn').disabled = true;
  showLoading('Buscando en FBRef...');

  try {
    const res = await fetch('/api/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: q }),
    });

    const data = await res.json();

    if (data.error) {
      showError(data.error);
      return;
    }

    if (data.parsed) {
      showResults(data.parsed);
    } else if (data.raw) {
      render(`<div class="results"><div class="raw-text">
        <div class="section-label">Resultado</div>
        <p>${data.raw}</p>
      </div></div>`);
    } else {
      showError('No se obtuvieron resultados. Intenta de nuevo.');
    }

    // Save to history
    history = [q, ...history.filter(h => h !== q)].slice(0, 8);
    localStorage.setItem('fbref_history', JSON.stringify(history));

  } catch (err) {
    showError('Error de conexión: ' + err.message);
  } finally {
    isLoading = false;
    $('searchBtn').disabled = false;
  }
}

$('query').addEventListener('keydown', e => { if (e.key === 'Enter') doSearch(); });
showEmpty();
</script>
</body>
</html>"""


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/api/search', methods=['POST'])
def search():
    if not ANTHROPIC_API_KEY:
        return jsonify({"error": "API key no configurada. Añade ANTHROPIC_API_KEY en las variables de entorno."})

    data = request.get_json()
    query = data.get('query', '').strip()
    if not query:
        return jsonify({"error": "Escribe un nombre de jugador, equipo o liga."})

    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            tools=[{"type": "web_search_20250305", "name": "web_search"}],
            messages=[
                {"role": "user", "content": f"Dame todas las estadísticas disponibles de: {query}"}
            ],
        )

        # Extract text from response
        full_text = ""
        for block in response.content:
            if block.type == "text":
                full_text += block.text

        if not full_text.strip():
            return jsonify({"error": "La búsqueda no devolvió resultados. Intenta con otro nombre."})

        # Try to parse JSON
        cleaned = full_text.strip().replace("```json", "").replace("```", "").strip()

        parsed = None
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            import re
            match = re.search(r'\{[\s\S]*\}', cleaned)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                except json.JSONDecodeError:
                    pass

        if parsed and (parsed.get('player_name') or parsed.get('team_name')):
            if 'competitions' not in parsed:
                parsed['competitions'] = []
            return jsonify({"parsed": parsed})
        else:
            return jsonify({"raw": full_text[:3000]})

    except anthropic.APIError as e:
        return jsonify({"error": f"Error de la API: {str(e)}"})
    except Exception as e:
        return jsonify({"error": f"Error inesperado: {str(e)}"})


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
