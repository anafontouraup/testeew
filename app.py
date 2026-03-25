#!/usr/bin/env python3
"""Dany: chatbot de imóveis com modo CLI, scraping e aplicativo web local."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen


@dataclass
class Imovel:
    titulo: str
    preco: float | None
    bairro: str
    quartos: int | None
    area_m2: float | None
    url: str


def _parse_numero(texto: str) -> float | None:
    if not texto:
        return None
    normalizado = texto.replace("R$", "").replace(".", "").replace(" ", "")
    normalizado = normalizado.replace(",", ".")
    encontrado = re.search(r"\d+(?:\.\d+)?", normalizado)
    return float(encontrado.group()) if encontrado else None


def _parse_inteiro(texto: str) -> int | None:
    numero = _parse_numero(texto)
    return int(numero) if numero is not None else None


def carregar_seletores() -> dict[str, str]:
    arquivo = Path("selectors.json")
    if not arquivo.exists():
        raise FileNotFoundError(
            "Arquivo selectors.json não encontrado. Crie o arquivo com os seletores CSS do site."
        )
    return json.loads(arquivo.read_text(encoding="utf-8"))


def _baixar_html(url: str, timeout: int) -> str:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 DanyBot/1.0"})
    with urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def raspar_imoveis(url: str, timeout: int = 20) -> list[Imovel]:
    seletores = carregar_seletores()
    html = _baixar_html(url, timeout=timeout)

    from bs4 import BeautifulSoup  # type: ignore

    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select(seletores["card"])

    imoveis: list[Imovel] = []
    for card in cards:
        titulo = card.select_one(seletores["titulo"])
        preco = card.select_one(seletores["preco"])
        bairro = card.select_one(seletores["bairro"])
        quartos = card.select_one(seletores["quartos"])
        area = card.select_one(seletores["area"])
        link = card.select_one(seletores["link"])

        imoveis.append(
            Imovel(
                titulo=titulo.get_text(strip=True) if titulo else "Sem título",
                preco=_parse_numero(preco.get_text(" ", strip=True) if preco else ""),
                bairro=bairro.get_text(strip=True) if bairro else "Não informado",
                quartos=_parse_inteiro(quartos.get_text(strip=True) if quartos else ""),
                area_m2=_parse_numero(area.get_text(strip=True) if area else ""),
                url=link.get("href", "") if link else "",
            )
        )
    return imoveis


def carregar_demo() -> list[Imovel]:
    arquivo = Path("demo_imoveis.json")
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    return [Imovel(**item) for item in dados]


def filtrar_imoveis(
    imoveis: Iterable[Imovel],
    bairro: str | None = None,
    preco_max: float | None = None,
    quartos_min: int | None = None,
) -> list[Imovel]:
    resultado: list[Imovel] = []
    for item in imoveis:
        if bairro and bairro.lower() not in item.bairro.lower():
            continue
        if preco_max is not None and (item.preco is None or item.preco > preco_max):
            continue
        if quartos_min is not None and (item.quartos is None or item.quartos < quartos_min):
            continue
        resultado.append(item)
    return resultado


def responder(pergunta: str, imoveis: list[Imovel]) -> dict[str, object]:
    texto = pergunta.lower()

    bairro = None
    bairros = {i.bairro for i in imoveis if i.bairro and i.bairro != "Não informado"}
    for b in bairros:
        if b.lower() in texto:
            bairro = b
            break

    preco_max = None
    match_preco = re.search(r"at[eé]\s*(\d+[\d\.]*)", texto)
    if match_preco:
        preco_max = float(match_preco.group(1).replace(".", ""))

    quartos_min = None
    match_quartos = re.search(r"(\d+)\s*quartos?", texto)
    if match_quartos:
        quartos_min = int(match_quartos.group(1))

    filtrados = filtrar_imoveis(imoveis, bairro=bairro, preco_max=preco_max, quartos_min=quartos_min)
    resposta = [asdict(i) for i in filtrados[:10]]
    texto_resp = f"Encontrei {len(filtrados)} imóvel(is)."
    if not filtrados:
        texto_resp = "Não encontrei imóveis com esses critérios no momento."
    return {"mensagem": texto_resp, "imoveis": resposta}


def salvar_demo_template() -> None:
    demo = [
        asdict(Imovel("Apartamento Solar", 420000, "Centro", 2, 72, "https://invicta/imovel/1")),
        asdict(Imovel("Casa Jardim", 690000, "Batel", 3, 130, "https://invicta/imovel/2")),
        asdict(Imovel("Cobertura Horizonte", 950000, "Água Verde", 4, 190, "https://invicta/imovel/3")),
    ]
    Path("demo_imoveis.json").write_text(json.dumps(demo, ensure_ascii=False, indent=2), encoding="utf-8")


def criar_handler(imoveis: list[Imovel]):
    html = """<!doctype html>
<html lang='pt-br'>
<head>
  <meta charset='utf-8'/>
  <meta name='viewport' content='width=device-width, initial-scale=1'/>
  <title>Dany - Invicta Imóveis</title>
  <style>
    body { font-family: Arial, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; }
    input, button { padding: .7rem; font-size: 1rem; }
    input { width: 70%; }
    button { width: 25%; }
    .card { border: 1px solid #ddd; border-radius: 8px; padding: 10px; margin: 8px 0; }
  </style>
</head>
<body>
  <h1>Dany (Online aqui)</h1>
  <p>Pergunte: <em>"quero 3 quartos até 700000 no batel"</em></p>
  <input id='pergunta' placeholder='Digite sua pergunta' />
  <button onclick='buscar()'>Consultar</button>
  <p id='msg'></p>
  <div id='lista'></div>
<script>
async function buscar(){
  const p = document.getElementById('pergunta').value;
  const res = await fetch('/api/chat?pergunta=' + encodeURIComponent(p));
  const data = await res.json();
  document.getElementById('msg').innerText = data.mensagem;
  const lista = document.getElementById('lista');
  lista.innerHTML = '';
  for (const i of data.imoveis) {
    const preco = i.preco ? `R$ ${Math.round(i.preco).toLocaleString('pt-BR')}` : 'preço não informado';
    lista.innerHTML += `<div class='card'><strong>${i.titulo}</strong><br>${i.bairro} • ${preco} • ${i.quartos ?? '-'} quartos<br><a href='${i.url}' target='_blank'>${i.url}</a></div>`;
  }
}
</script>
</body>
</html>"""

    class Handler(BaseHTTPRequestHandler):
        def _json(self, payload: dict[str, object], status: int = 200) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/":
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/chat":
                pergunta = parse_qs(parsed.query).get("pergunta", [""])[0]
                return self._json(responder(pergunta, imoveis))
            return self._json({"erro": "rota não encontrada"}, status=404)

        def log_message(self, format: str, *args: object) -> None:
            return

    return Handler


def rodar_web(imoveis: list[Imovel], host: str, port: int) -> None:
    server = ThreadingHTTPServer((host, port), criar_handler(imoveis))
    print(f"Aplicativo online local em http://{host}:{port}")
    server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Chatbot Dany com scraping de imóveis")
    parser.add_argument("url", nargs="?", help="URL da página de listagem de imóveis")
    parser.add_argument("--demo", action="store_true", help="Carrega dados locais de demonstração")
    parser.add_argument("--pergunta", help="Executa uma única pergunta e encerra")
    parser.add_argument("--gerar-demo", action="store_true", help="Gera arquivo demo_imoveis.json de exemplo")
    parser.add_argument("--web", action="store_true", help="Sobe aplicativo web local")
    parser.add_argument("--host", default="127.0.0.1", help="Host do servidor web")
    parser.add_argument("--port", type=int, default=8080, help="Porta do servidor web")
    args = parser.parse_args()

    if args.gerar_demo:
        salvar_demo_template()
        print("Arquivo demo_imoveis.json criado com sucesso.")
        return

    if args.demo:
        imoveis = carregar_demo()
    elif args.url:
        imoveis = raspar_imoveis(args.url)
    else:
        raise SystemExit("Informe uma URL ou use --demo.")

    if args.web:
        rodar_web(imoveis, args.host, args.port)
        return

    print(f"Base atualizada com {len(imoveis)} imóvel(is).")
    if args.pergunta:
        resultado = responder(args.pergunta, imoveis)
        print(resultado["mensagem"])
        for item in resultado["imoveis"]:
            print(f"- {item['titulo']} | {item['bairro']} | {item['preco']}")
        return

    print("Digite sua pergunta (ou 'sair'):")
    while True:
        pergunta = input("> ").strip()
        if pergunta.lower() in {"sair", "exit", "quit"}:
            print("Até mais!")
            break
        resposta = responder(pergunta, imoveis)
        print(resposta["mensagem"])


if __name__ == "__main__":
    main()
