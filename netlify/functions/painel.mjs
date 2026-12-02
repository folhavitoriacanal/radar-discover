// Página inicial: busca no GitHub o relatório mais recente (site/index.html) e mostra.
// Assim cada coleta aparece na hora, sem precisar publicar o site de novo no Netlify.
const { GITHUB_TOKEN, GITHUB_REPO, GITHUB_BRANCH = "main" } = process.env;

export default async () => {
  const r = await fetch(
    `https://api.github.com/repos/${GITHUB_REPO}/contents/site/index.html?ref=${GITHUB_BRANCH}`,
    {
      headers: {
        Authorization: `Bearer ${GITHUB_TOKEN}`,
        Accept: "application/vnd.github.raw+json",
        "User-Agent": "radar-discover",
      },
    },
  );
  const html = r.ok
    ? await r.text()
    : `<!doctype html><meta charset="utf-8"><title>Radar Discover</title>
<p style="font-family:system-ui;padding:24px">O painel ainda não tem relatório (GitHub respondeu ${r.status}).
Rode o radar uma vez pela aba Actions do GitHub e recarregue esta página.</p>`;
  return new Response(html, {
    status: r.ok ? 200 : 503,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
  });
};

export const config = { path: ["/", "/index.html"] };
