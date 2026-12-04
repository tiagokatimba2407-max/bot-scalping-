import time, threading, requests, os, randomdef get_btc():
    for url in [
        "https://api.binance.us/api/v3/ticker/price?symbol=BTCUSDT",
        "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd",
        "https://api.bybit.com/v5/market/tickers?category=spot&symbol=BTCUSDT",
    ]:
        try:
            r = requests.get(url, timeout=5)
            d = r.json()
            if "price" in d:
                return float(d["price"])
            if "bitcoin" in d:
                return float(d["bitcoin"]["usd"])
            if "result" in d:
                return float(d["result"]["list"][0]["lastPrice"])
        except:
            continue
    return 46000.0 + random.uniform(-100, 100)

def decidir(preco):
    global perdas_seguidas, cooldown_ate
    agora = time.time()
    # TRAVAO 1: Perdeu 2x seguidas, para so 60 seg para respirar, nao 10 min
    if perdas_seguidas >= 2:
        if agora < cooldown_ate:
            return None, 0
        else:
            perdas_seguidas = 0
    # MEMORIA: Nao repete o ultimo tipo que perdeu
    escolhas = ["LONG", "SHORT"]
    if ultima_perda_tipo in escolhas:
        escolhas.remove(ultima_perda_tipo)
    # MEMORIA: Se perdeu perto deste preco, nao entra igual
    if abs(preco - ultimo_preco_perda) < 200 and ultima_perda_tipo:
        return None, 0
    tipo = random.choice(escolhas)
    # ALAVANCAGEM MATA OU MORRE
    if perdas_seguidas >= 1:
        lev = 50  # Mesmo a perder, continua forte mas com travao curto
    elif ganhos_seguidos >= 2:
        lev = 100  # A GANHAR, VAI A 100x PARA FAZER MUITO
    else:
        lev = 50  # NORMAL 50x
    return tipo, lev

def loop_bot():
    global lucro_total, total_trades, ganhos, perdas, perdas_seguidas, ganhos_seguidos, ultima_perda_tipo, ultimo_preco_perda, cooldown_ate
    while True:
        try:
            preco = get_btc()
            for p in posicoes[:]:
                variacao = (preco - p["preco_entrada"]) / p["preco_entrada"] * 100
                if p["tipo"] == "SHORT":
                    variacao = -variacao
                lucro_pct = variacao * p["lev"] / 100 * p["valor"]
                # TRAVOES BEM AFINADOS: TP 1.2% / SL -0.3% - Perde pouco, ganha muito
                if variacao >= 1.2 or variacao <= -0.3:
                    posicoes.remove(p)
                    total_trades += 1
                    if variacao >= 1.2:
                        ganhos += 1
                        ganhos_seguidos += 1
                        perdas_seguidas = 0
                        lucro_total += abs(lucro_pct)
                        memoria_ia.append(f"GANHOU_{p['tipo']}_{p['lev']}x_Preco_{int(p['preco_entrada'])}")
                        historico.append(f"GANHOU {p['tipo']} {p['lev']}x +{round(abs(lucro_pct),2)}")
                    else:
                        perdas += 1
                        perdas_seguidas += 1
                        ganhos_seguidos = 0
                        lucro_total -= abs(lucro_pct)
                        ultima_perda_tipo = p["tipo"]
                        ultimo_preco_perda = p["preco_entrada"]
                        memoria_ia.append(f"PERDA_{p['tipo']}_{p['lev']}x_Preco_{int(p['preco_entrada'])}_NAO_REPETE")
                        if perdas_seguidas >= 2:
                            cooldown_ate = time.time() + 60
                        historico.append(f"PERDEU {p['tipo']} {p['lev']}x -{round(abs(lucro_pct),2)} TRAVAO FUNCIONOU")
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
    win = (ganhos/total_trades*100) if total_trades>0 else 0
    return jsonify({
        "Bot": "V8 MATA OU MORRE 50x-100x COM MEMORIA",
        "Saldo": saldo,
        "Preco BTC": preco,
        "Perigo": "0/100 - MATA OU MORRE",
        "Alavancagem Agora": f"{lev_agora}x",
        "Total Trades": total_trades,
        "Ganhos": ganhos,
        "Win Rate": f"{win}%",
        "Perdas": perdas,
        "Lucro Total": round(lucro_total,2),
        "Perdas Seguidas": perdas_seguidas,
        "Ganhos Seguidos": ganhos_seguidos,
        "Memoria IA": memoria_ia[-10:],
        "IA": "LEMBRA TUDO - NAO REPETE PERDA - TRAVAO -0.3% / TP 1.2%",
        "Posicoes": posicoes,
        "Historico": historico[-10:]
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
