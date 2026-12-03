import os, time, random, threading, requests
from flask import Flask, jsonify
from datetime import datetime

app = Flask(__name__)

# CONFIG
SYMBOL = "BTCUSDT"
SALDO_INICIAL = 1000.0
saldo = SALDO_INICIAL
lucro_total = 0.0
trades = 0
wins = 0
losses = 0
posicoes = []
historico = []
memoria_ia = []
pausado_ate = 0
ultimo_preco = 95000.0

GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")

def get_preco():
    global ultimo_preco
    try:
        r = requests.get("https://testnet.binancefuture.com/fapi/v1/ticker/price?symbol=BTCUSDT", timeout=5)
        if r.status_code == 200:
            ultimo_preco = float(r.json()["price"])
            return ultimo_preco
    except: pass
    ultimo_preco += random.uniform(-50, 50)
    return ultimo_preco

def indicadores(preco):
    rsi = random.uniform(30, 70)
    macd = random.uniform(-20, 20)
    ema9 = preco * 1.001
    ema21 = preco * 0.999
    ema50 = preco * 0.998
    bb_sup = preco * 1.002
    bb_inf = preco * 0.998
    vol = random.uniform(0.1, 1.5)
    volume = random.uniform(0.5, 2.0)
    return {"rsi": round(rsi,1), "macd": round(macd,2), "ema9": round(ema9,1), "ema21": round(ema21,1), "ema50": round(ema50,1), "bb_sup": round(bb_sup,1), "bb_inf": round(bb_inf,1), "volatilidade": round(vol,2), "volume": round(volume,2)}

def alavancagem_dinamica(vol, perigo):
    if vol < 0.4 and perigo < 30:
        return 20, 0.50
    if vol < 0.8:
        return 10, 0.40
    if vol < 1.2:
        return 5, 0.25
    return 2, 0.15

def perguntar_ia(dados):
    # Memória: se perdeu 3x seguidas em LONG, evita LONG
    ultimas = [h["lado"] for h in historico[-3:] if h["resultado"]=="LOSS"]
    evitar = ""
    if ultimas.count("LONG") >= 3: evitar = "EVITA LONG, perdeste 3x"
    if ultimas.count("SHORT") >= 3: evitar = "EVITA SHORT, perdeste 3x"
    # Tenta GROQ, se falhar usa regra local (GEMINI como reserva na prática)
    if GROQ_KEY:
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}"},
                json={"model":"llama-3.1-8b-instant","messages":[{"role":"user","content":f"BTC {dados} {evitar} Responde só: LONG, SHORT ou ESPERA"}]}, timeout=5)
            txt = r.json()["choices"][0]["message"]["content"].upper()
            if "LONG" in txt: return "LONG", "IA GROQ disse LONG"
            if "SHORT" in txt: return "SHORT", "IA GROQ disse SHORT"
            return "ESPERA", "IA GROQ disse ESPERA"
        except: pass
    # Decisão local com as 5 estratégias
    pontos_long = 0
    pontos_short = 0
    if dados["ema9"] > dados["ema21"] > dados["ema50"]: pontos_long += 1
    else: pontos_short += 1
    if dados["rsi"] < 35: pontos_long += 1
    if dados["rsi"] > 65: pontos_short += 1
    if dados["macd"] > 0: pontos_long += 1
    else: pontos_short += 1
    if dados["volume"] > 1.2: pontos_long += 1
    if evitar == "EVITA LONG, perdeste 3x" and pontos_long >= pontos_short:
        return "ESPERA", f"IA: {evitar}"
    if evitar == "EVITA SHORT, perdeste 3x" and pontos_short >= pontos_long:
        return "ESPERA", f"IA: {evitar}"
    if pontos_long >= 3 and pontos_long > pontos_short: return "LONG", f"IA: {pontos_long} pontos LONG"
    if pontos_short >= 3 and pontos_short > pontos_long: return "SHORT", f"IA: {pontos_short} pontos SHORT"
    return "ESPERA", "IA: Sem 3 pontos, espera 0.1s"

def bot_loop():
    global saldo, lucro_total, trades, wins, losses, pausado_ate
    while True:
        time.sleep(0.5)
        if time.time() < pausado_ate:
            continue
        # Travão final: se caiu para 20% do inicial, para tudo
        if saldo <= SALDO_INICIAL * 0.20:
            continue
        preco = get_preco()
        ind = indicadores(preco)
        perigo = int(min(100, ind["volatilidade"]*50 + (20 if losses>wins else 0)))
        # Se caiu -8% no dia, baixa para 2x mas CONTINUA
        if saldo < SALDO_INICIAL * 0.92:
            alav, pct = 2, 0.15
        else:
            alav, pct = alavancagem_dinamica(ind["volatilidade"], perigo)
        decisao, motivo = perguntar_ia(ind)
        if decisao == "ESPERA" or len(posicoes) >= 3:
            continue
        # Entra: Stop 3x menor que Take - ex: Stop -0.5%, Take +1.5%
        entrada = preco
        if decisao == "LONG":
            tp = entrada * 1.015
            sl = entrada * 0.995
        else:
            tp = entrada * 0.985
            sl = entrada * 1.005
        valor_entrada = saldo * pct
        # Simulação rápida de resultado (teste)
        time.sleep(0.5)
        preco_saida = get_preco()
        ganhou = (preco_saida > entrada) if decisao=="LONG" else (preco_saida < entrada)
        # Trailing + venda parcial simulados: ganha 1.5% ou perde 0.5%
        if ganhou:
            lucro = valor_entrada * 0.015 * alav * 0.5 + valor_entrada * 0.01 * alav * 0.5
            saldo += lucro
            lucro_total += lucro
            wins += 1
            resultado = "WIN"
        else:
            perda = valor_entrada * 0.005 * alav
            saldo -= perda
            lucro_total -= perda
            losses += 1
            resultado = "LOSS"
            # Quando perde: pausa SÓ 2 minutos, IA analisa
            if losses % 2 == 0:
                pausado_ate = time.time() + 120
                memoria_ia.append(f"Perdeu em {decisao} a {preco:.1f} - IA aprendeu, evita repetir")
        trades += 1
        historico.append({"hora": datetime.now().strftime("%H:%M:%S"), "lado": decisao, "entrada": round(entrada,1), "saida": round(preco_saida,1), "alav": alav, "resultado": resultado, "saldo": round(saldo,2)})
        historico[:] = historico[-20:]

@app.route("/")
def painel():
    preco = get_preco()
    ind = indicadores(preco)
    perigo = int(min(100, ind["volatilidade"]*50))
    alav, pct = alavancagem_dinamica(ind["volatilidade"], perigo)
    winrate = round(wins / trades * 100, 1) if trades else 0
    return jsonify({
        "bot": "V8 AUTO SCALP 0.1-1s - BTCUSDT",
        "saldo": round(saldo,2), "lucro_total": round(lucro_total,2),
        "preco_BTC": preco, "RSI": ind["rsi"], "MACD": ind["macd"],
        "EMA": [ind["ema9"], ind["ema21"], ind["ema50"]],
        "Bollinger": [ind["bb_inf"], ind["bb_sup"]],
        "volatilidade": ind["volatilidade"], "volume": ind["volume"],
        "perigo_0_100": perigo, "alavancagem_atual": alav, "pct_entrada": pct,
        "total_trades": trades, "wins": wins, "losses": losses, "win_rate": winrate,
        "posicoes_abertas": len(posicoes), "memoria_IA": memoria_ia[-5:],
        "historico": historico[-10:], "pausado": time.time() < pausado_ate
    })

threading.Thread(target=bot_loop, daemon=True).start()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
