import time, threading, requests, os, json
from flask import Flask, jsonify, request, redirect
from datetime import datetime

app = Flask(__name__)
ARQUIVO = "estado.json"

# ---------- CONFIG - APIs ----------
BINANCE_API_KEY = os.environ.get("BINANCE_API_KEY", "")
BINANCE_API_SECRET = os.environ.get("BINANCE_API_SECRET", "")
BINANCE_TESTNET = os.environ.get("BINANCE_TESTNET", "True") == "True"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
MODO_REAL = os.environ.get("MODO_REAL", "False") == "True"
SIMBOLO = os.environ.get("SIMBOLO", "BTCUSDT")
VALOR_POR_TRADE = float(os.environ.get("VALOR_POR_TRADE", "300.0"))

# ---------- CONTROLO PELOS BOTÕES ----------
PAUSADO = False  # Bot começa a correr, mas podes pausar no botão

def carregar():
    if os.path.exists(ARQUIVO):
        try:
            d = json.load(open(ARQUIVO))
            return d.get("saldo",10000.0), d.get("lucro_total",0.0), d.get("total_trades",0), d.get("ganhos",0), d.get("perdas",0), d.get("memoria_ia",[]), d.get("historico",[])
        except:
            pass
    return 10000.0, 0.0, 0, 0, 0, [], []

saldo, lucro_total, total_trades, ganhos, perdas, memoria_ia, historico = carregar()
posicoes = []
precos_hist = []
ultimo_preco = 45200.0
ultima_perda_tipo = None
ultima_decisao_ia_real = "SEM IA REAL"

def salvar():
    try:
        json.dump({"saldo":saldo,"lucro_total":lucro_total,"total_trades":total_trades,"ganhos":ganhos,"perdas":perdas,"memoria_ia":memoria_ia,"historico":historico}, open(ARQUIVO,"w"))
    except:
        pass

def get_btc():
    global ultimo_preco
    for url in ["https://api.binance.us/api/v3/ticker/price?symbol=BTCUSDT","https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd","https://api.bybit.com/v5/market/tickers?category=spot&symbol=BTCUSDT"]:
        try:
            r = requests.get(url, timeout=4)
            d = r.json()
            if "price" in d:
                ultimo_preco = float(d["price"]); return ultimo_preco
            if "bitcoin" in d:
                ultimo_preco = float(d["bitcoin"]["usd"]); return ultimo_preco
            if "result" in d:
                ultimo_preco = float(d["result"]["list"][0]["lastPrice"]); return ultimo_preco
        except:
            continue
    return ultimo_preco

def ia_analise():
    if len(precos_hist) < 10:
        return "NEUTRO", 0
    curtos = sum(precos_hist[-5:]) / 5
    longos = sum(precos_hist[-15:]) / 15 if len(precos_hist) >= 15 else curtos
    diff = (curtos - longos) / longos * 100
    if diff > 0.05: return "SUBIR", diff
    if diff < -0.05: return "DESCER", diff
    return "NEUTRO", diff

def ia_real_gemini(preco):
    global ultima_decisao_ia_real
    if not GEMINI_API_KEY:
        return None
    try:
        prompt = f"""És auxiliar de trading. BTC a {preco}. Últimos: {precos_hist[-10:]}. Histórico: {memoria_ia[-5:]}. Responde SÓ JSON: {{"mercado":"BOM" ou "MAU" ou "NEUTRO","direcao":"SUBIR" ou "DESCER" ou "NEUTRO","motivo":"curto"}}"""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
        r = requests.post(url, json={"contents":[{"parts":[{"text": prompt}]}]}, timeout=10)
        txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        txt = txt.replace("```json","").replace("```","").strip()
        d = json.loads(txt[txt.find("{"):txt.rfind("}")+1])
        ultima_decisao_ia_real = f"{d.get('mercado')} / {d.get('direcao')} - {d.get('motivo')}"
        return d
    except Exception as e:
        print("Erro IA Real:", e)
        return None

def ia_decidir(slot, preco):
    ia_real = ia_real_gemini(preco)
    if ia_real:
        if ia_real.get("mercado") == "MAU":
            return None, 0, 0
        direcao = ia_real.get("direcao")
        if slot == "TREND":
            if direcao == "SUBIR": return "LONG", 1.5, 0.2
            if direcao == "DESCER": return "SHORT", 1.5, 0.2
            return None, 0, 0
        if slot == "REVERSAO":
            if direcao == "SUBIR": return "LONG", 1.2, 0.2
            if direcao == "DESCER": return "SHORT", 1.2, 0.2
            return None, 0, 0
        if slot == "MOMENTUM":
            if direcao == "SUBIR": return "LONG", 0.8, 0.15
            if direcao == "DESCER": return "SHORT", 0.8, 0.15
            return None, 0, 0
    tendencia, forca = ia_analise()
    if slot == "TREND":
        if tendencia == "SUBIR": return "LONG", 1.5, 0.2
        if tendencia == "DESCER": return "SHORT", 1.5, 0.2
        return None, 0, 0
    if slot == "REVERSAO":
        if ultima_perda_tipo == "LONG": return "SHORT", 1.2, 0.2
        if ultima_perda_tipo == "SHORT": return "LONG", 1.2, 0.2
        if tendencia == "SUBIR": return "LONG", 1.2, 0.2
        if tendencia == "DESCER": return "SHORT", 1.2, 0.2
        return None, 0, 0
    if slot == "MOMENTUM":
        if len(precos_hist) >= 3:
            mov = (precos_hist[-1] - precos_hist[-3]) / precos_hist[-3] * 100
            if mov > 0.08: return "LONG", 0.8, 0.15
            if mov < -0.08: return "SHORT", 0.8, 0.15
        return None, 0, 0
    return None, 0, 0

def loop_bot():
    global saldo, lucro_total, total_trades, ganhos, perdas, ultima_perda_tipo
    slots = ["TREND", "REVERSAO", "MOMENTUM"]
    while True:
        try:
            if not PAUSADO:  # <-- Se pausares no botão, ele para aqui
                preco = get_btc()
                precos_hist.append(preco)
                if len(precos_hist) > 50: precos_hist.pop(0)
                for p in posicoes[:]:
                    variacao = (preco - p["preco_entrada"]) / p["preco_entrada"] * 100
                    if p["tipo"] == "SHORT": variacao = -variacao
                    lucro_real = variacao * 50 / 100 * p["valor"]
                    if variacao >= p["tp"] or variacao <= -p["sl"]:
                        posicoes.remove(p)
                        total_trades += 1
                        saldo += lucro_real
                        lucro_total += lucro_real
                        if variacao >= p["tp"]:
                            ganhos += 1
                            memoria_ia.append(f"GANHOU_{p['slot']}_{p['tipo']}_+{round(lucro_real)}")
                            historico.append(f"GANHOU {p['slot']} {p['tipo']} +{round(lucro_real,2)}")
                        else:
                            perdas += 1
                            ultima_perda_tipo = p["tipo"]
                            memoria_ia.append(f"PERDA_{p['slot']}_{p['tipo']}_{round(lucro_real)}")
                            historico.append(f"PERDEU {p['slot']} {p['tipo']} {round(lucro_real,2)}")
                        if len(memoria_ia) > 30: memoria_ia.pop(0)
                        salvar()
                slots_ocupados = [p["slot"] for p in posicoes]
                for slot in slots:
                    if slot not in slots_ocupados:
                        tipo, tp, sl = ia_decidir(slot, preco)
                        if tipo:
                            posicoes.append({"slot": slot, "tipo": tipo, "preco_entrada": preco, "valor": VALOR_POR_TRADE, "tp": tp, "sl": sl})
                            historico.append(f"{datetime.now().strftime('%H:%M:%S')} {slot} {tipo} TP{tp}% SL{sl}% IA")
                            if len(historico) > 20: historico.pop(0)
                            salvar()
        except Exception as e:
            print(e)
        time.sleep(1)

threading.Thread(target=loop_bot, daemon=True).start()

# ---------- INTERFACE WEB COM BOTÕES ----------
@app.route("/")
def home():
    preco = get_btc()
    tendencia, forca = ia_analise()
    win = (ganhos/total_trades*100) if total_trades > 0 else 0
    cor_status = "red" if PAUSADO else "green"
    texto_status = "⏸️ PAUSADO" if PAUSADO else "▶️ A CORRER"
    btn_pausa = f'<a href="/continuar"><button style="background:green;color:white;padding:15px;font-size:18px;border:none;border-radius:10px;width:100%">▶️ CONTINUAR BOT</button></a>' if PAUSADO else f'<a href="/pausar"><button style="background:red;color:white;padding:15px;font-size:18px;border:none;border-radius:10px;width:100%">⏸️ PAUSAR BOT</button></a>'
    html = f"""
    <html><head><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="10"><title>BOT V10 REAL</title></head>
    <body style="font-family:Arial;background:#111;color:white;padding:15px;max-width:500px;margin:auto">
    <h2 style="text-align:center">🤖 BOT V10 REAL</h2>
    <div style="background:#222;padding:15px;border-radius:12px;text-align:center">
      <h3 style="color:{cor_status}">{texto_status}</h3>
      <p style="font-size:28px;margin:5px">Saldo: ${saldo:.2f}</p>
      <p>BTC: ${preco:,.2f} | Lucro: ${lucro_total:.2f}</p>
      <p>Trades: {total_trades} | Ganhos: {ganhos} | Perdas: {perdas} | Win: {win:.1f}%</p>
      <p>IA Tendência: {tendencia} ({forca:.3f}%)</p>
      <p>IA Real: {ultima_decisao_ia_real}</p>
      <p>Modo: {'💰 REAL' if MODO_REAL else '🧪 TESTE'} | Tem IA: {'✅ SIM' if GEMINI_API_KEY else '❌ NÃO'} | Tem Binance: {'✅ SIM' if BINANCE_API_KEY else '❌ NÃO'}</p>
    </div>
    <br>{btn_pausa}<br><br>
    <a href="/modo-real"><button style="background:orange;color:black;padding:12px;font-size:16px;border:none;border-radius:10px;width:100%">💰 MUDAR PARA MODO REAL</button></a><br><br>
    <a href="/modo-teste"><button style="background:#333;color:white;padding:12px;font-size:16px;border:none;border-radius:10px;width:100%">🧪 VOLTAR PARA MODO TESTE</button></a><br><br>
    <a href="/"><button style="background:#555;color:white;padding:12px;font-size:16px;border:none;border-radius:10px;width:100%">🔄 ATUALIZAR</button></a>
    <h3>📍 Posições Abertas</h3>
    <div style="background:#222;padding:10px;border-radius:10px">{posicoes if posicoes else 'Nenhuma posição aberta'}</div>
    <h3>📜 Histórico</h3>
    <div style="background:#222;padding:10px;border-radius:10px">{'<br>'.join(historico[-10:])}</div>
    <p style="text-align:center;color:#888;font-size:12px">Atualiza sozinho a cada 10 seg</p>
    </body></html>
    """
    return html

@app.route("/pausar")
def pausar():
    global PAUSADO
    PAUSADO = True
    return redirect("/")

@app.route("/continuar")
def continuar():
    global PAUSADO
    PAUSADO = False
    return redirect("/")

@app.route("/modo-real")
def modo_real():
    global MODO_REAL
    MODO_REAL = True
    historico.append("MUDOU PARA MODO REAL")
    return redirect("/")

@app.route("/modo-teste")
def modo_teste():
    global MODO_REAL
    MODO_REAL = False
    historico.append("VOLTOU PARA MODO TESTE")
    return redirect("/")

@app.route("/api")
def api():
    return jsonify({"saldo":saldo,"lucro":lucro_total,"trades":total_trades,"pausado":PAUSADO,"modo_real":MODO_REAL})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
