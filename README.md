# Dany Scraper Chatbot (Invicta Imóveis)

## Entrega "online aqui mesmo"

Suba o app web local agora:

```bash
python app.py --demo --web --host 0.0.0.0 --port 8080
```

Depois abra no navegador: `http://localhost:8080`

## Consulta rápida via terminal

```bash
python app.py --demo --pergunta "quero 3 quartos até 700000"
```

## Modo scraping real

```bash
pip install -r requirements.txt
cp selectors.example.json selectors.json
python app.py "https://SEU_SITE/listagem" --web
```
