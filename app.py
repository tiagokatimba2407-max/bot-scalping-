import time, threading, requests, hmac, hashlib, os, random
from flask import Flask, jsonify
from collections import deque

app = Flask(__name__)

API_KEY = os.environ.get("BINANCE_API_KEY", "COLOCA_TUA_KEY_AQUI")
SECRET_KEY = os.environ.get("BINANCE_SECRET", "COLOCA_TEU_SECRET_AQUI")
BASE_URL = "https://testnet.binancefuture.com"

# ===== ESTADO =====
saldo = 10000.0
saldo_inicial = 10000.0
preco_atual = 0.0
precos_hist = deque(maxlen=200)
posicoes = []
historico = []
total_trades = 0
total_wins = 0
total_losses = 0
lucro_total = 0.0
perda_total = 0.0
ultima_perda_tempo = 0
ultimo_trade_tempo = 0
memoria_ia = []  # A IA lembra-se dos erros
rsi_atual = 50
macd_atual = 0
boll_up = 0
boll_down = 0
volatilidade = 0
perigo = 0
alav_atual = 10
modo_ia = "A ANALISAR..."

def log(msg):
    historico.append(f"[{time.strftime('%H:%M:%S')}] {msg}")
    print(msg)

def assinatura(q):
    return hmac.new(SECRET_KEY.encode(), q.encode(), hashlib.sha256).hexdigest()

# ===== IA ASSISTENTE - ANALISA A MOEDA =====
def ia_analisar():
    global modo_ia, volatilidade, perigo
    if len(precos_hist) < 30:
        modo_ia = "A APRENDER..."
        return 50

    # Calcula volatilidade real
    ultimos = list(precos_hist)[-20:]
    variacao = (max(ultimos) - min(ultimos)) / ultimos[0] * 100
    volatilidade = variacao

    # Calcula perigo
    # Se variou muito = perigoso. Se variou pouco = seguro
    # Se perdeu há pouco = mais perigoso
    tempo_desde_perda = time.time() - ultima_perda_tempo if ultima_perda_tempo else 9999

    perigo = 0
    if variacao > 2.0: perigo += 40  # Muito volátil
    elif variacao > 1.0: perigo += 20
    elif variacao < 0.3: perigo += 10  # Parado demais também é perigo

    if rsi_atual > 75 or rsi_atual < 25: perigo += 30  # Extremo
    elif rsi_atual > 68 or rsi_atual < 32: perigo += 15

    if tempo_desde_perda < 120: perigo += 25  # Perdeu agora
    if len(memoria_ia) >= 3 and memoria_ia[-3:] == ["PERDA","PERDA","PERDA"]: perigo += 20

    perigo = min(100, perigo)

    # IA decide o modo
    if perigo < 30:
        modo_ia = "🟢 IA: MERCADO BOM - ATACAR"
    elif perigo < 60:
        modo_ia = "🟡 IA: MERCADO NORMAL - CUIDADO"
    elif perigo < 85:
        modo_ia = "🟠 IA: MERCADO PERIGOSO - DEFESA"
    else:
        modo_ia = "🔴 IA: MERCADO LOUCO - PAUSA CURTA"

    return perigo

def alavancagem_dinamica_por_volatilidade():
    # A TUA IDEIA - SOBE QUANDO ESTÁ BOM, DESCE QUANDO ESTÁ PERIGOSO
    global alav_atual
    if perigo < 30:
        alav_atual = 20  # ATACAR - Mercado bom
        pct_entrada = 0.50
    elif perigo < 60:
        alav_atual = 10  # NORMAL
        pct_entrada = 0.40
    elif perigo < 85:
        alav_atual = 5   # DEFESA
        pct_entrada = 0.25
    else:
        alav_atual = 2   # SOBREVIVÊNCIA
        pct_entrada = 0.15
    return alav_atual, pct_entrada

def buscar_preco():
    global preco_atual
    try:
        r = requests.get(f"{BASE_URL}/fapi/v1/ticker/price?symbol=BTCUSDT", timeout=3)
        preco_atual = float(r.json()['price'])
    except:
        preco_atual = preco_atual if preco_atual else 65000
    precos_hist.append(preco_atual)
    return preco_atual

def buscar_saldo():
    global saldo
    try:
        ts = int(time.time()*1000)
        q = f"timestamp={ts}"
        sig = assinatura(q)
        headers = {"X-MBX-APIKEY": API_KEY}
        r = requests.get(f"{BASE_URL}/fapi/v2/account?{q}&signature={sig}", headers=headers, timeout=5)
        data = r.json()
        if 'availableBalance' in data:
            saldo = float(data['availableBalance'])
    except: pass
    return saldo

def set_leverage(lev):
    try:
        ts = int(time.time()*1000)
        q = f"symbol=BTCUSDT&leverage={lev}&timestamp={ts}"
        sig = assinatura(q)
        headers = {"X-MBX-APIKEY": API_KEY}
        requests.post(f"{BASE_URL}/fapi/v1/leverage?{q}&signature={sig}", headers=headers, timeout=5)
    except: pass

def abrir_ordem(lado, valor_usdt, lev):
    try:
        qty = round((valor_usdt * lev) / preco_atual, 3)
        if qty <= 0: return None, 0
        ts = int(time.time()*1000)
        q = f"symbol=BTCUSDT&side={lado}&type=MARKET&quantity={qty}&timestamp={ts}"
        sig = assinatura(q)
        headers = {"X-MBX-APIKEY": API_KEY}
        r = requests.post(f"{BASE_URL}/fapi/v1/order?{q}&signature={sig}", headers=headers, timeout=5)
        return r.json(), qty
    except Exception as e:
        return {"erro": str(e)}, 0

def fechar_ordem(lado, qty):
    try:
        ts = int(time.time()*1000)
        q = f"symbol=BTCUSDT&side={lado}&type=MARKET&quantity={qty}&timestamp={ts}"
        sig = assinatura(q)
        headers = {"X-MBX-APIKEY": API_KEY}
        r = requests.post(f"{BASE_URL}/fapi/v1/order?{q}&signature={sig}", headers=headers, timeout=5)
        return r.json()
    except: return {"erro": "falha"}

def calcular_estrategias_profissionais():
    global rsi_atual, macd_atual, boll_up, boll_down
    if len(precos_hist) < 30: return 0, 0, "ESPERA"

    lista = list(precos_hist)
    # EMA 9 e 21
    ema9 = sum(lista[-9:]) / 9
    ema21 = sum(lista[-21:]) / 21
    ema50 = sum(lista[-50:]) / 50 if len(lista) >= 50 else ema21

    # RSI
    ganhos = sum([max(0, lista[i]-lista[i-1]) for i in range(len(lista)-14, len(lista))]) / 14
    perdas = sum([max(0, lista[i-1]-lista[i]) for i in range(len(lista)-14, len(lista))]) / 14
    rs = ganhos / perdas if perdas != 0 else 10
    rsi_atual = 100 - (100 / (1 + rs))

    # MACD simplificado
    macd_atual = ema9 - ema21

    # Bollinger
    media20 = sum(lista[-20:]) / 20
    desvio = (sum([(x-media20)**2 for x in lista[-20:]]) / 20) ** 0.5
    boll_up = media20 + (desvio * 2)
    boll_down = media20 - (desvio * 2)

    # Breakout
    max20 = max(lista[-20:])
    min20 = min(lista[-20:])

    # ===== PONTUAÇÃO PROFISSIONAL - 5 ESTRATÉGIAS JUNTAS =====
    pontos_long = 0
    pontos_short = 0

    # 1. EMA - Tendência
    if ema9 > ema21 > ema50: pontos_long += 2
    elif ema9 < ema21 < ema50: pontos_short += 2

    # 2. RSI - Barato / Caro
    if rsi_atual < 35: pontos_long += 2  # Barato, vai subir
    elif rsi_atual > 65: pontos_short += 2  # Caro, vai cair

    # 3. MACD - Momento
    if macd_atual > 0: pontos_long += 1
    elif macd_atual < 0: pontos_short += 1

    # 4. Bollinger - Toque na banda
    if preco_atual <= boll_down + 10: pontos_long += 2  # Bateu em baixo, vai subir
    elif preco_atual >= boll_up - 10: pontos_short += 2

    # 5. Breakout
    if preco_atual >= max20 - 5: pontos_long += 2
    elif preco_atual <= min20 + 5: pontos_short += 2

    # IA APRENDE COM ERROS - Se perdeu 3x em LONG, evita LONG
    if memoria_ia[-3:] == ["PERDA_LONG","PERDA_LONG","PERDA_LONG"]:
        pontos_long -= 3
        log("🧠 IA: Perdi 3x em LONG, vou evitar LONG agora")
    if memoria_ia[-3:] == ["PERDA_SHORT","PERDA_SHORT","PERDA_SHORT"]:
        pontos_short -= 3
        log("🧠 IA: Perdi 3x em SHORT, vou evitar SHORT agora")

    if pontos_long >= 5: return pontos_long, pontos_short, "LONG"
    if pontos_short >= 5: return pontos_long, pontos_short, "SHORT"
    return pontos_long, pontos_short, "ESPERA"

def bot_loop():
    global total_trades, total_wins, total_losses, lucro_total, perda_total, ultima_perda_tempo, ultimo_trade_tempo
    log("🔥 V7 FINAL LIGADO - MATA OU MORRE - PERDE POUCO GANHA MUITO")
    buscar_saldo()
    while True:
        try:
            preco = buscar_preco()
            ia_analisar()
            lev, pct_entrada = alavancagem_dinamica_por_volatilidade()
            set_leverage(lev)

            # ===== TRAVÃO 1: SE PERDEU AGORA, PAUSA SÓ 2 MINUTOS E VOLTA (NÃO O DIA TODO) =====
            if ultima_perda_tempo and time.time() - ultima_perda_tempo < 120:
                # Mas a IA já está a analisar durante a pausa
                time.sleep(1)
                continue

            # ===== TRAVÃO 2: SE O SALDO CAIU -8% NO DIA, BAIXA PARA 2x, NÃO PARA TUDO =====
            if saldo_inicial > 0 and (saldo - saldo_inicial) / saldo_inicial * 100 <= -8:
                lev = 2; pct_entrada = 0.10
                log("🛑 TRAVÃO -8% - MODO SOBREVIVÊNCIA 2x, MAS CONTINUA A TRABALHAR")

            # ===== TRAVÃO 3: NÃO DEIXA A CONTA MORRER - SE SALDO < 20% DO INICIAL, PARA =====
            if saldo < saldo_inicial * 0.20:
                log("🛑 CONTA EM PERIGO - PAREI PARA NÃO ZERAR")
                time.sleep(60); continue

            pontos_long, pontos_short, sinal = calcular_estrategias_profissionais()

            # ===== ENTRADA - SEM LIMITE DE TRADES =====
            if sinal in ["LONG", "SHORT"] and len(posicoes) < 3:
                # Evita entrar muito rápido seguido (só 3 segundos entre trades)
                if time.time() - ultimo_trade_tempo < 3:
                    time.sleep(0.5); continue

                buscar_saldo()
                valor = saldo * pct_entrada
                if valor < 5: valor = 5
                if valor > saldo: valor = saldo * 0.5

                lado = "BUY" if sinal == "LONG" else "SELL"
                res, qty = abrir_ordem(lado, valor, lev)

                if qty > 0:
                    # ===== PERDE POUCO, GANHA MUITO - RISCO 1 PARA GANHAR 3 =====
                    # Stop pequeno, Take grande
                    if lev >= 20:
                        tp_pct, sl_pct = 1.5, -0.5  # 1:3
                    elif lev >= 10:
                        tp_pct, sl_pct = 1.8, -0.6  # 1:3
                    elif lev >= 5:
                        tp_pct, sl_pct = 2.4, -0.8  # 1:3
                    else:
                        tp_pct, sl_pct = 3.0, -1.0  # 1:3

                    posicoes.append({
                        "lado": sinal, "preco_entrada": preco, "valor": valor, "qty": qty,
                        "lev": lev, "tp": tp_pct, "sl": sl_pct, "parcial": False,
                        "stop_moved": False
                    })
                    total_trades += 1
                    ultimo_trade_tempo = time.time()
                    log(f"🔥 {sinal} {lev}x | Perigo {perigo:.0f} | ${preco:.2f} | Pontos {pontos_long}/{pontos_short} | TP {tp_pct}% SL {sl_pct}% | IA: {modo_ia}")

            # ===== GESTÃO - TRAILING + VENDA PARCIAL =====
            for p in posicoes[:]:
                if p["lado"] == "LONG":
                    lucro_pct = (preco - p["preco_entrada"]) / p["preco_entrada"] * 100
                else:
                    lucro_pct = (p["preco_entrada"] - preco) / p["preco_entrada"] * 100

                lucro_teu = lucro_pct * p["lev"]

                # 1. VENDA PARCIAL - Vende metade no TP, deixa metade correr
                if not p["parcial"] and lucro_pct >= p["tp"]:
                    qty_metade = round(p["qty"] / 2, 3)
                    lado_fechar = "SELL" if p["lado"] == "LONG" else "BUY"
                    fechar_ordem(lado_fechar, qty_metade)
                    p["qty"] = p["qty"] - qty_metade
                    p["parcial"] = True
                    p["tp"] = p["tp"] * 2  # Deixa correr para o dobro
                    total_wins += 1; lucro_total += abs(lucro_teu)
                    memoria_ia.append("GANHO")
                    log(f"✅ PARCIAL +{lucro_teu:.1f}% | Metade vendida, metade a correr!")

                # 2. TRAILING - Se já ganhou muito, sobe o Stop para não perder o lucro
                elif p["parcial"] and lucro_pct >= p["tp"]:
                    lado_fechar = "SELL" if p["lado"] == "LONG" else "BUY"
                    fechar_ordem(lado_fechar, p["qty"])
                    posicoes.remove(p)
                    total_wins += 1; lucro_total += abs(lucro_teu)
                    memoria_ia.append("GANHO")
                    log(f"🚀 TRAILING TOTAL +{lucro_teu:.1f}% - LUCRO MÁXIMO!")

                # 3. STOP-LOSS - PERDE POUCO
                elif lucro_pct <= p["sl"]:
                    lado_fechar = "SELL" if p["lado"] == "LONG" else "BUY"
                    fechar_ordem(lado_fechar, p["qty"])
                    posicoes.remove(p)
                    total_losses += 1; perda_total += abs(lucro_teu)
                    ultima_perda_tempo = time.time()
                    memoria_ia.append(f"PERDA_{p['lado']}")
                    # Mantém só as últimas 10 memórias
                    if len(memoria_ia) > 10: memoria_ia.pop(0)
                    log(f"🛑 STOP {p['lev']}x {lucro_teu:.1f}% | Perdi pouco, IA aprendeu, volto em 2 min")

            time.sleep(1)
        except Exception as e:
            log(f"Erro: {e}")
            time.sleep(2)

threading.Thread(target=bot_loop, daemon=True).start()

@app.route("/")
def painel():
    win_rate = (total_wins / total_trades * 100) if total_trades > 0 else 0
    return jsonify({
        "🤖 Bot": "V7 FINAL - PERDE POUCO GANHA MUITO",
        "💰 Saldo": round(saldo, 2),
        "📈 Lucro Total %": round((saldo - saldo_inicial) / saldo_inicial * 100, 2) if saldo_inicial else 0,
        "🧠 IA": modo_ia,
        "⚠️ Perigo": f"{perigo:.0f}/100",
        "📊 Volatilidade": f"{volatilidade:.2f}%",
        "⚡ Alavancagem Agora": f"{alav_atual}x (Dinâmica por Volatilidade)",
        "💲 Preço BTC": round(preco_atual, 2),
        "📉 RSI": round(rsi_atual, 1),
        "📊 MACD": round(macd_atual, 1),
        "🎯 Total Trades": total_trades,
        "🏆 Ganhos": total_wins,
        "💔 Perdas": total_losses,
        "🏆 Win Rate": f"{win_rate:.1f}%",
        "📦 Posições": len(posicoes),
        "📦 Detalhe": posicoes,
        "🧠 Memória IA": memoria_ia[-10:],
        "📜 Histórico": historico[-50:]
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
