import time, threading, requests, os, random
from flask import Flask, jsonify
from datetime import datetime

app = Flask(__name__)
saldo = 10000.0
lucro_total = 0.0
total_trades = 0
ganhos = 0
perdas = 0
posicoes = []
historico = []
memoria_ia = []
perdas_seguidas = 0
ganhos_seguidos = 0
ultima_perda_tipo = None
ultimo_preco_perda = 0
cooldown_ate = 0
ultimo_preco = 46000.0

def get_btc():
    global ultimo_preco
    for url in [
        "https://api.binance.us/api/v3/ticker/price?symbol=BTCUSDT",
        "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd",
        "https://api.bybit.com/v5/market/tickers?category=spot&symbol=BTCUSDT",
    ]:
        try:
            r = requests.get(url, timeout=5)
            d = r.json()
            if "price" in d:
                ultimo_preco = float(d["price"])
                return ultimo_preco
            if "bitcoin" in d:
                ultimo_preco = float(d["bitcoin"]["usd"])
                return ultimo_preco
            if "result" in d:
                ultimo_preco = float(d["result"]["list"][0]["lastPrice"])
                return ultimo_preco
        except:
            continue
    ultimo_preco = ultimo_preco + random.uniform(-50, 50)
    return ultimo_preco

def decidir(preco):
    global perdas_seguidas, ganhos_seguidos, ultima_perda_tipo, ultimo_preco_perda, cooldown_ate
    agora = time.time()
    if perdas_seguidas >= 2:
        if agora < cooldown_ate:
            return None, 0
        else:
            perdas_seguidas = 0
    escolhas = ["LONG", "SHORT"]
    if ultima_perda_tipo in escolhas:
        escolhas.remove(ultima_perda_tipo)
    if ultimo_preco_perda != 0 and abs(preco - ultimo_preco_perda) < 200 and ultima_perda_tipo:
        return None, 0
    tipo = random.choice(escolhas)
    if perdas_seguidas >= 1:
        lev = 50
    elif ganhos_seguidos >= 2:
        lev = 100
    else:
        lev = 50
    return tipo, lev

def loop_bot():
    global saldo, lucro_total, total_trades, ganhos, perdas, perdas_seguidas, ganhos_seguidos, ultima_perda_tipo, ultimo_preco_perda, cooldown_ate
    while True:
        try:
            preco = get_btc()
            for p in posicoes[:]:
                variacao = (preco - p["preco_entrada"]) / p["preco_entrada"] * 100
                if p["tipo"] == "SHORT":
                    variacao = -variacao
                lucro_real = variacao * p["lev"] / 100 * p["valor"]
                if variacao >= 1.2 or variacao <= -0.3:
                    posicoes.remove(p)
                    total_trades += 1
                    saldo += lucro_real
                    lucro_total += lucro_real
                    if variacao >= 1.2:
                        ganhos += 1
                        ganhos_seguidos += 1
                        perdas_seguidas = 0
                        memoria_ia.append(f"GANHOU_{p['tipo']}_{p['lev']}x_Preco_{int(p['preco_entrada'])}")
                        historico.append(f"GANHOU {p['tipo']} {p['lev']}x +{round(lucro_real,2)}")
                    else:
                        perdas += 1
                        perdas_seguidas += 1
                        ganhos_seguidos = 0
                        ultima_perda_tipo = p["tipo"]
                        ultimo_preco_perda = p["preco_entrada"]
                        memoria_ia.append(f"PERDA_{p['tipo']}_{p['lev']}x_Preco_{int(p['preco_entrada'])}_NAO_REPETE")
                        if perdas_seguidas >= 2:
                            cooldown_ate = time.time() + 60
                        historico.append(f"PERDEU {p['tipo']} {p['lev']}x {round(lucro_real,2)} TRAVAO")
                    if len(memoria_ia) > 30:
                        memoria_ia.pop(0)
            if len(posicoes) < 5:
                tipo, lev = decidir(preco)
                if tipo:
                    posicoes.append({"tipo": tipo, "lev": lev, "preco_entrada": preco, "valor": 300.0, "qty": 300.0/preco, "sl": -0.3, "tp": 1.2})
                    historico.append(f"{datetime.now().strftime('%H:%M:%S')} {tipo} {lev}x MATA OU MORRE")
                    if len(historico) > 20:
                        historico.pop(0)
        except Exception as e:
            print(e)
        time.sleep(1)

threading.Thread(target=loop_bot, daemon=True).start()

@app.route("/")
def home():
    preco = get_btc()
    lev_agora = 100 if ganhos_seguidos >= 2 else 50
    win = (ganhos/total_trades*100) if total_trades > 0 else 0
    return jsonify({
        "Bot": "V8.2 MATA OU MORRE 50x-100x CORRIGIDO",
        "Saldo": round(saldo, 2),
        "Preco BTC": preco,
        "Perigo": "0/100",
        "Alavancagem Agora": f"{lev_agora}x",
        "Total Trades": total_trades,
        "Ganhos": ganhos,
        "Win Rate": f"{win}%",
        "Perdas": perdas,
        "Lucro Total": round(lucro_total, 2),
        "Perdas Seguidas": perdas_seguidas,
        "Ganhos Seguidos": ganhos_seguidos,
        "Memoria IA": memoria_ia[-10:],
        "IA": "LEMBRA TUDO - TRAVAO -0.3% / TP 1.2%",
        "Posicoes": posicoes,
        "Historico": historico[-10:]
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
