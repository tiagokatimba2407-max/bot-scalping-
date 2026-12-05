import time, threading, requests, os, json
from flask import Flask, jsonify
from datetime import datetime

app = Flask(__name__)
ARQUIVO = "estado.json"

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

# --- IA: ANALISA TENDENCIA SOZINHA ---
def ia_analise():
    if len(precos_hist) < 10:
        return "NEUTRO", 0
    curtos = sum(precos_hist[-5:]) / 5
    longos = sum(precos_hist[-15:]) / 15 if len(precos_hist) >= 15 else curtos
    diff = (curtos - longos) / longos * 100
    if diff > 0.05:
        return "SUBIR", diff
    if diff < -0.05:
        return "DESCER", diff
    return "NEUTRO", diff

def ia_decidir(slot, preco):
    tendencia, forca = ia_analise()
    # SLOT A - TREND: segue tendencia
    if slot == "TREND":
        if tendencia == "SUBIR":
            return "LONG", 1.5, 0.2
        if tendencia == "DESCER":
            return "SHORT", 1.5, 0.2
        return None, 0, 0
    # SLOT B - REVERSAO: faz contrario da ultima perda
    if slot == "REVERSAO":
        if ultima_perda_tipo == "LONG":
            return "SHORT", 1.2, 0.2
        if ultima_perda_tipo == "SHORT":
            return "LONG", 1.2, 0.2
        if tendencia == "SUBIR":
            return "LONG", 1.2, 0.2
        if tendencia == "DESCER":
            return "SHORT", 1.2, 0.2
        return None, 0, 0
    # SLOT C - MOMENTUM: so entra se mexeu rapido
    if slot == "MOMENTUM":
        if len(precos_hist) >= 3:
            mov = (precos_hist[-1] - precos_hist[-3]) / precos_hist[-3] * 100
            if mov > 0.08:
                return "LONG", 0.8, 0.15
            if mov < -0.08:
                return "SHORT", 0.8, 0.15
        return None, 0, 0
    return None, 0, 0

def loop_bot():
    global saldo, lucro_total, total_trades, ganhos, perdas, ultima_perda_tipo
    slots = ["TREND", "REVERSAO", "MOMENTUM"]
    while True:
        try:
            preco = get_btc()
            precos_hist.append(preco)
            if len(precos_hist) > 50:
                precos_hist.pop(0)
            # FECHA POSICOES - CADA UMA COM SEU TP/SL
            for p in posicoes[:]:
                variacao = (preco - p["preco_entrada"]) / p["preco_entrada"] * 100
                if p["tipo"] == "SHORT":
                    variacao = -variacao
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
                    if len(memoria_ia) > 30:
                        memoria_ia.pop(0)
                    salvar()
            # ABRE POSICOES - CADA SLOT INDEPENDENTE
            slots_ocupados = [p["slot"] for p in posicoes]
            for slot in slots:
                if slot not in slots_ocupados:
                    tipo, tp, sl = ia_decidir(slot, preco)
                    if tipo:
                        posicoes.append({"slot": slot, "tipo": tipo, "preco_entrada": preco, "valor": 300.0, "tp": tp, "sl": sl})
                        historico.append(f"{datetime.now().strftime('%H:%M:%S')} {slot} {tipo} TP{tp}% SL{sl}% IA")
                        if len(historico) > 20:
                            historico.pop(0)
                        salvar()
        except Exception as e:
            print(e)
        time.sleep(1)

threading.Thread(target=loop_bot, daemon=True).start()

@app.route("/")
def home():
    preco = get_btc()
    tendencia, forca = ia_analise()
    win = (ganhos/total_trades*100) if total_trades > 0 else 0
    return jsonify({
        "Bot": "V10 IA INDEPENDENTE - 100% FUNCIONAL",
        "Saldo": round(saldo, 2),
        "Preco BTC": preco,
        "IA Tendencia": tendencia,
        "IA Forca": round(forca, 4),
        "Total Trades": total_trades,
        "Ganhos": ganhos,
        "Win Rate": f"{round(win,1)}%",
        "Perdas": perdas,
        "Lucro Total": round(lucro_total, 2),
        "Memoria IA": memoria_ia[-10:],
        "Posicoes": posicoes,
        "Historico": historico[-10:]
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
