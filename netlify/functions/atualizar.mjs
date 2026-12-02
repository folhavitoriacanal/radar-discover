// POST /api/atualizar -> pede ao GitHub para rodar o radar agora
// GET  /api/atualizar -> informa como está a última coleta (o painel consulta enquanto espera)
const ESPERA_MINUTOS = 10; // intervalo mínimo entre coletas, evita cliques repetidos

const { GITHUB_TOKEN, GITHUB_REPO, GITHUB_BRANCH = "main" } = process.env;
const API = `https://api.github.com/repos/${GITHUB_REPO}/actions/workflows/radar.yml`;
const CABECALHOS = {
  Authorization: `Bearer ${GITHUB_TOKEN}`,
  Accept: "application/vnd.github+json",
  "User-Agent": "radar-discover",
};

const responder = (dados, status = 200) =>
  Response.json(dados, { status, headers: { "Cache-Control": "no-store" } });

async function ultimaColeta() {
  const r = await fetch(`${API}/runs?per_page=1`, { headers: CABECALHOS });
  if (!r.ok) throw new Error(`GitHub respondeu ${r.status}`);
  const run = (await r.json()).workflow_runs?.[0];
  return run && { criada: run.created_at, status: run.status, conclusao: run.conclusion };
}

export default async (req) => {
  try {
    const ultima = await ultimaColeta();
    if (req.method !== "POST") return responder({ ultima });

    if (ultima && ultima.status !== "completed") return responder({ estado: "rodando", ultima });
    const minutos = ultima ? (Date.now() - Date.parse(ultima.criada)) / 60000 : Infinity;
    if (minutos < ESPERA_MINUTOS) {
      const faltam = Math.ceil(ESPERA_MINUTOS - minutos);
      return responder({
        estado: "recente",
        mensagem: `O painel foi atualizado há pouco. Tente de novo em ${faltam} min.`,
      }, 429);
    }

    const r = await fetch(`${API}/dispatches`, {
      method: "POST",
      headers: CABECALHOS,
      body: JSON.stringify({ ref: GITHUB_BRANCH }),
    });
    if (!r.ok) throw new Error(`GitHub respondeu ${r.status}`);
    return responder({ estado: "iniciado" });
  } catch (erro) {
    return responder({ estado: "erro", mensagem: `Falha ao falar com o GitHub (${erro.message}).` }, 502);
  }
};

export const config = { path: "/api/atualizar" };
