#!/usr/bin/env bash
# =============================================================================
# Sondagem da API externa RotaCerta
#
# Levanta o comportamento da API antes de escrevermos o nosso cliente:
# autenticação e refresh, paginação, filtros, detalhe, endpoints citados no
# bundle do front, varredura completa (com perfil dos campos) e rate limit.
# Nos endpoints de dados só faz GET; os únicos POST são os de autenticação.
#
# O script se comporta como o nosso cliente deverá se comportar: respeita o
# rate limit, repete respostas 5xx intermitentes e refaz o login quando o
# access token (120s) expira.
#
# Uso:      bash docs/sondagem.sh [caminho/do/.env]
# Requer:   bash, curl, jq, column
# Saída:    resumo no terminal; respostas brutas em $OUT_DIR (padrão: diretório
#           temporário, fora do repositório: os headers contêm o cookie de refresh)
# Opcional: RC_TOKEN_EXPIRADO=<jwt vencido> testa a resposta de token expirado
# Análise dos resultados: docs/relatorio-sondagem.md
# =============================================================================
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-$RAIZ/.env}"
[[ -f "$ENV_FILE" ]] || { echo "Arquivo .env não encontrado: $ENV_FILE" >&2; exit 1; }
set -a; source "$ENV_FILE"; set +a
: "${RC_BASE_URL:?defina no .env}" "${RC_LOGIN:?defina no .env}" "${RC_PASSWORD:?defina no .env}"
RC_CLIENT="${RC_CLIENT:-portal-web/3.4.1}"

API="$RC_BASE_URL/api/_"
OUT="${OUT_DIR:-$(mktemp -d -t rotacerta-sondagem-XXXX)}"; mkdir -p "$OUT"
LOG="$OUT/requisicoes.tsv"; JAR="$OUT/cookies.txt"; : > "$LOG"; : > "$JAR"
BRT='<-03>3'   # America/Sao_Paulo (sem horário de verão), sem depender de tzdata
RITMO=1        # 1 = respeita o rate limit; 0 apenas enquanto medimos o limite
N=0; STATUS=""; TIME=""; BODY=""; HDRS=""; TOKEN=""

# ------------------------------------------------------------------ helpers --
if [[ -t 1 ]]; then CT=$'\033[1;36m'; CA=$'\033[33m'; C0=$'\033[0m'; else CT=""; CA=""; C0=""; fi
titulo() { printf '\n%s== %s ==%s\n' "$CT" "$*" "$C0"; }
linha()  { printf '  %-50s %s\n' "$1" "$2"; }
aviso()  { printf '  %s%s%s\n' "$CA" "$*" "$C0"; }
header() { grep -i "^$1:" "$HDRS" 2>/dev/null | tail -1 | cut -d: -f2- | tr -d '\r '; }

# req <rótulo> <args do curl...>  → STATUS, TIME, BODY, HDRS
#   429     → espera o Retry-After e tenta de novo (até 3x)
#   5xx/000 → até 2 novas tentativas (a API falha de forma intermitente)
#   janela  → pausa quando X-Ratelimit-Remaining chega a 1
req() {
  local rotulo="$1" t=0 meta espera resta reset; shift
  while :; do
    t=$((t + 1)); N=$((N + 1))
    BODY="$OUT/$(printf '%04d' "$N").body"; HDRS="${BODY%.body}.headers"
    meta=$(curl -sS --max-time 30 -o "$BODY" -D "$HDRS" -w '%{http_code} %{time_total}' "$@" 2>>"$OUT/curl.err") || true
    STATUS=${meta%% *}; TIME=${meta##* }; [[ -n "$STATUS" ]] || STATUS=000
    printf '%s\t%s\t%s\t%s\n' "$N" "$STATUS" "$TIME" "$rotulo" >> "$LOG"
    if [[ "$STATUS" == 429 && $RITMO == 1 && $t -le 3 ]]; then
      espera=$(header retry-after); [[ "$espera" =~ ^[0-9]+$ ]] || espera=60
      aviso "429 em \"$rotulo\": aguardando ${espera}s"; sleep "$espera"; continue
    fi
    if [[ "$STATUS" =~ ^(5..|000)$ && $t -le 2 ]]; then
      aviso "$STATUS em \"$rotulo\": nova tentativa"; sleep 1; continue
    fi
    resta=$(header x-ratelimit-remaining); reset=$(header x-ratelimit-reset)
    if [[ $RITMO == 1 && "$resta" =~ ^[0-9]+$ && "$reset" =~ ^[0-9]+$ ]] && (( resta <= 1 )); then
      aviso "janela do rate limit esgotada: aguardando $((reset + 1))s"; sleep $((reset + 1))
    fi
    return 0
  done
}

# api_get <rótulo> <caminho> [chave=valor ...]  GET autenticado; refaz o login no 401
api_get() {
  local rotulo="$1" caminho="$2" t p params=(); shift 2
  for p in "$@"; do params+=(--data-urlencode "$p"); done
  for t in 1 2; do
    req "$rotulo" -G "$API$caminho" -H 'accept: application/json' \
        -H "authorization: Bearer $TOKEN" -H "x-rc-client: $RC_CLIENT" "${params[@]}"
    [[ "$STATUS" == 401 && $t == 1 ]] || return 0
    login
  done
}

# resumo_com <rótulo> <headers...>  GET /v2/painel/resumo com headers controlados
resumo_com() { req "$1" -G "$API/v2/painel/resumo" -H 'accept: application/json' "${@:2}"; }
renovar()    { req "$1" -X POST "$API/auth/renovar" "${@:2}"; }

corpo_login() { jq -nc --arg l "$RC_LOGIN" --arg s "${1:-$RC_PASSWORD}" '{login: $l, senha: $s}'; }
login() {
  req "POST /auth/sessao" -X POST "$API/auth/sessao" -H 'content-type: application/json' \
      -H "x-rc-client: $RC_CLIENT" -c "$JAR" --data "$(corpo_login)"
  [[ "$STATUS" == 200 ]] && TOKEN=$(j .access_token)
}

j()      { jq -r "$1" "$BODY" 2>/dev/null || echo '∅'; }
jc()     { jq -c "$1" "$BODY" 2>/dev/null || echo '∅'; }
st()     { printf '%s (%ss)' "$STATUS" "$TIME"; }
nao200() { [[ "$STATUS" == 200 ]] || seguro "${1:-140}"; }
seguro() {  # trecho do corpo, com campos *token* ocultados
  { jq -c 'walk(if type == "object" then with_entries(if (.key | test("token"; "i")) then .value = "<oculto>" else . end) else . end)' "$BODY" 2>/dev/null \
    || tr '\n\r\t' '   ' < "$BODY"; } | head -c "${1:-200}"
}
contagem()   { sort | uniq -c | sort -rn | awk '{printf "%s×%s  ", $1, $2}'; }
cookie_rt()  { grep -i '^set-cookie: *rc_rt=' "$HDRS" | sed -E 's/.*rc_rt=([^;]*).*/\1/I' | tr -d '\r'; }
jwt_claims() {
  local p; p=$(cut -d. -f2 <<<"$1" | tr '_-' '/+')
  while (( ${#p} % 4 )); do p+='='; done
  base64 -d <<<"$p" 2>/dev/null
}

echo "Sondagem RotaCerta: $(date '+%Y-%m-%d %H:%M:%S %z')"
echo "Base: $API"
echo "Respostas brutas: $OUT"

# ============================================================================
titulo "0. Descoberta: endpoints citados no bundle do front"
# ============================================================================
req "GET /login (html)" "$RC_BASE_URL/login"
linha "GET /login" "$(st) $(header content-type)"
B="$OUT/bundle"; mkdir -p "$B"; : > "$B/todos.js"
for a in $(grep -oE '/assets/[^"'"'"' <>]+\.js' "$BODY" | sort -u); do
  curl -sS --max-time 30 "$RC_BASE_URL$a" >> "$B/todos.js"; echo >> "$B/todos.js"
done
linha "JS do front baixado" "$(du -h "$B/todos.js" | cut -f1)"
echo "  caminhos de API no bundle:"
grep -oE '["'"'"'`]/(v[0-9]+|auth|conta|painel)[A-Za-z0-9_./${}-]*' "$B/todos.js" | cut -c2- | sort -u \
  | tee "$B/endpoints.txt" | sed 's/^/    /'
echo "  cliente HTTP do front (headers e renovação):"
tr ';' '\n' < "$B/todos.js" | grep -F -e 'X-RC-Client' -e '/auth/renovar' | cut -c1-200 | sed 's/^/    /'

# ============================================================================
titulo "1. Autenticação"
# ============================================================================
req "login sem x-rc-client" -X POST "$API/auth/sessao" -H 'content-type: application/json' --data "$(corpo_login)"
linha "login sem header x-rc-client" "$(st) $(seguro 160)"
req "login senha errada" -X POST "$API/auth/sessao" -H 'content-type: application/json' \
    -H "x-rc-client: $RC_CLIENT" --data "$(corpo_login senha-errada-sondagem)"
linha "login com senha errada" "$(st) $(seguro 160)"

login
[[ -n "$TOKEN" && "$TOKEN" != null ]] || { echo "Login falhou: $(st) $(seguro)" >&2; exit 1; }
CLAIMS=$(jwt_claims "$TOKEN")
linha "login válido" "$(st) $(seguro 200)"
linha "  cookie de refresh" "$(grep -i '^set-cookie: *rc_rt=' "$HDRS" | sed -E 's/rc_rt=[^;]*/rc_rt=<valor>/I' | cut -d: -f2- | tr -d '\r')"
linha "  claims do JWT" "$(jq -c . <<<"$CLAIMS" 2>/dev/null)"
linha "  validade do access token" "$(jq -r '"\(.exp - .iat)s"' <<<"$CLAIMS" 2>/dev/null)"
TOKEN_A="$TOKEN"; RT_1=$(cookie_rt)

SIG=${TOKEN##*.}; [[ "${SIG:5:1}" == a ]] && C=b || C=a
resumo_com "sem Authorization" -H "x-rc-client: $RC_CLIENT"
linha "resumo sem Authorization" "$(st) $(seguro 160)"
resumo_com "assinatura adulterada" -H "x-rc-client: $RC_CLIENT" -H "authorization: Bearer ${TOKEN%.*}.${SIG:0:5}$C${SIG:6}"
linha "token com assinatura adulterada" "$(st) $(seguro 160)"
if [[ -n "${RC_TOKEN_EXPIRADO:-}" ]]; then
  resumo_com "token expirado" -H "x-rc-client: $RC_CLIENT" -H "authorization: Bearer $RC_TOKEN_EXPIRADO"
  linha "token expirado" "$(st) $(seguro 160)"
fi
resumo_com "sem x-rc-client" -H "authorization: Bearer $TOKEN"
linha "resumo sem header x-rc-client" "$(st) $(nao200 160)"
resumo_com "x-rc-client diferente" -H "authorization: Bearer $TOKEN" -H 'x-rc-client: sondagem/0.0.1'
linha "resumo com x-rc-client diferente" "$(st) $(nao200 160)"

renovar "renovar sem cookie" -H "x-rc-client: $RC_CLIENT"
linha "renovar sem cookie" "$(st) $(seguro 160)"
renovar "renovar sem x-rc-client" -b "$JAR" -c "$JAR"
linha "renovar com cookie, sem x-rc-client" "$(st) $(nao200 160)"
renovar "renovar" -b "$JAR" -c "$JAR" -H "x-rc-client: $RC_CLIENT"
linha "renovar com cookie + x-rc-client" "$(st) $(seguro 200)"
if [[ "$STATUS" == 200 ]]; then
  RT_2=$(cookie_rt); TOKEN=$(j .access_token)
  linha "  rotaciona o cookie rc_rt" "$([[ -n "$RT_2" && "$RT_2" != "$RT_1" ]] && echo sim || echo não)"
  resumo_com "token anterior pós-renovar" -H "x-rc-client: $RC_CLIENT" -H "authorization: Bearer $TOKEN_A"
  linha "  access token anterior continua válido" "$(st)"
  renovar "reuso do rc_rt antigo" -H "x-rc-client: $RC_CLIENT" -H "cookie: rc_rt=$RT_1"
  linha "  reuso do rc_rt antigo" "$(st) $(seguro 160)"
  renovar "rc_rt atual após reuso" -b "$JAR" -c "$JAR" -H "x-rc-client: $RC_CLIENT"
  linha "  rc_rt atual depois do reuso do antigo" "$(st) $(nao200 160)"
fi

TOKEN_ANTES="$TOKEN"; login
resumo_com "token de sessão anterior" -H "x-rc-client: $RC_CLIENT" -H "authorization: Bearer $TOKEN_ANTES"
linha "token de outra sessão após novo login" "$(st)  (401 = uma sessão por conta)"
api_get "conta/estado" /conta/estado
linha "GET /conta/estado" "$(st) $(jc '{nome_empresa, login, liberado, fim_em, encerrado, perfil}')"

# ============================================================================
titulo "2. Listagem /v2/entregas"
# ============================================================================
api_get "listagem padrão" /v2/entregas
TOTAL=$(j .total); [[ "$TOTAL" =~ ^[0-9]+$ ]] || TOTAL=0
AMOSTRA=$(jc '.itens[0]'); a() { jq -r "$1" <<<"$AMOSTRA"; }; COD=$(a .codigo_rastreio)
linha "sem parâmetros" "$(st) $(jc '{pagina, por_pagina, total, total_paginas, itens: (.itens | length)}')"
linha "  chaves do item" "$(jc '.itens[0] | keys')"
linha "  ordem padrão (criado_em)" "$(j '[.itens[:3][].criado_em] | join("  ")')"
linha "  headers de rate limit" "$(grep -i '^x-ratelimit' "$HDRS" | tr -d '\r' | paste -sd' ')"

MAX_PP=0
for pp in 0 abc 20 50 51 100 1000; do
  api_get "por_pagina=$pp" /v2/entregas "por_pagina=$pp"
  linha "  por_pagina=$pp" "$(st) $([[ $STATUS == 200 ]] && jc '{por_pagina, itens: (.itens | length), total_paginas}' || seguro 140)"
  n=$(j '.itens | length'); [[ "$n" =~ ^[0-9]+$ ]] && (( n > MAX_PP )) && MAX_PP=$n
done
(( MAX_PP > 0 )) || MAX_PP=20
PAGS=$(( TOTAL > 0 ? (TOTAL + MAX_PP - 1) / MAX_PP : 1 ))
for pg in 0 "$PAGS" $((PAGS + 1)); do
  api_get "pagina=$pg" /v2/entregas "pagina=$pg" "por_pagina=$MAX_PP"
  linha "  pagina=$pg (por_pagina=$MAX_PP)" "$(st) itens=$(j '.itens | length') $(nao200 140)"
done

for o in -criado_em criado_em -atualizado_em atualizado_em invalido; do
  api_get "ordenar=$o" /v2/entregas "ordenar=$o" por_pagina=3
  linha "  ordenar=$o" "$(st) $([[ $STATUS == 200 ]] && jq -r --arg c "${o#-}" '[.itens[] | (.[$c] // .criado_em)[0:19]] | join("  ")' "$BODY" || seguro 140)"
done

SOMA=0; : > "$OUT/amostra.txt"
for s in aguardando_coleta coletada em_transferencia em_rota_entrega entregue ocorrencia devolvida cancelada todas ENTREGUE; do
  api_get "status=$s" /v2/entregas "status=$s" por_pagina=2
  t=$(j .total); linha "  status=$s" "$(st) total=$t $(nao200 120)"
  case $s in
    todas|ENTREGUE) ;;
    *) [[ "$t" =~ ^[0-9]+$ ]] && SOMA=$((SOMA + t)); jq -r '.itens[].codigo_rastreio' "$BODY" >> "$OUT/amostra.txt" 2>/dev/null ;;
  esac
done
linha "  soma dos 8 status / total sem filtro" "$SOMA / $TOTAL"
api_get "resumo" /v2/painel/resumo
linha "  resumo: soma de por_status" "$(j '[.por_status[]] | add')"
linha "  resumo: soma de por_uf / em_transito" "$(j '"\([.por_uf[]] | add) / \(.indicadores.em_transito)"')"

for u in SP sp SP,RJ; do
  api_get "uf_destino=$u" /v2/entregas "uf_destino=$u" por_pagina=1
  linha "  uf_destino=$u" "$(st) total=$(j .total) $(nao200 120)"
done

echo "  atualizado_desde (referência: 3h atrás):"
while IFS='|' read -r rot v; do
  api_get "atualizado_desde=$v" /v2/entregas "atualizado_desde=$v" ordenar=atualizado_em por_pagina=1
  linha "    $rot: $v" "$(st) total=$(j .total) mais_antigo=$(j '.itens[0].atualizado_em') $(nao200 120)"
done <<EOF
sem fuso, hora de Brasília|$(TZ="$BRT" date -d '-3 hours' +%Y-%m-%dT%H:%M)
com offset -03:00|$(TZ="$BRT" date -d '-3 hours' +%Y-%m-%dT%H:%M:%S-03:00)
UTC com Z|$(date -u -d '-3 hours' +%Y-%m-%dT%H:%M:%SZ)
sem fuso, hora UTC|$(date -u -d '-3 hours' +%Y-%m-%dT%H:%M)
só a data|$(TZ="$BRT" date +%Y-%m-%d)
inválido|lixo
EOF

echo "  busca:"
while IFS='|' read -r rot b; do
  api_get "busca=$b" /v2/entregas "busca=$b" por_pagina=1
  linha "    $rot: $b" "$(st) total=$(j .total) $(nao200 120)"
done <<EOF
código completo|$COD
código minúsculo|${COD,,}
código parcial|${COD:0:6}
nota fiscal|$(a .nota_fiscal)
pedido do cliente|$(a .pedido_cliente)
destinatário (1ª palavra)|$(a '.destinatario.nome | split(" ")[0]')
cidade destino|$(a .destinatario.cidade)
cidade origem|$(a .origem.cidade)
EOF

for p in incluir=ocorrencias expand=ocorrencias include=ocorrencias; do
  api_get "lista ?$p" /v2/entregas "$p" por_pagina=1
  linha "  ?$p" "$(st) item traz ocorrencias=$(j '.itens[0] | has("ocorrencias")')"
done
api_get "página mais antiga" /v2/entregas ordenar=-criado_em "por_pagina=$MAX_PP" "pagina=$PAGS"
linha "  entrega mais antiga (criado_em)" "$(j '.itens[-1].criado_em')"

# ============================================================================
titulo "3. Detalhe /v2/entregas/{codigo}"
# ============================================================================
api_get "detalhe" "/v2/entregas/$COD"
linha "detalhe de $COD" "$(st) chaves além da listagem: $(jq -c --argjson i "$AMOSTRA" 'keys - ($i | keys)' "$BODY" 2>/dev/null)"
api_get "detalhe minúsculo" "/v2/entregas/${COD,,}"
linha "código em minúsculas" "$(st) $(nao200 140)"
api_get "detalhe inexistente" /v2/entregas/RC000000000000
linha "código inexistente" "$(st) $(seguro 160)"
echo "  amostra (2 por status):"
: > "$OUT/detalhes.tsv"; : > "$OUT/tipos.txt"
while read -r c; do
  [[ -n "$c" ]] || continue
  api_get "detalhe $c" "/v2/entregas/$c"
  if [[ "$STATUS" != 200 ]]; then linha "    falha em $c" "$(st) $(seguro 120)"; continue; fi
  jq -r --arg t "$TIME" '[.codigo_rastreio, .status, (.ocorrencias | length),
      ((.ocorrencias | max_by(.ocorrido_em)) == .ultima_ocorrencia),
      ([.ocorrencias[].ocorrido_em] == ([.ocorrencias[].ocorrido_em] | sort)), $t] | @tsv' "$BODY" >> "$OUT/detalhes.tsv"
  jq -r '.ocorrencias[] | "\(.tipo) | \(.descricao)"' "$BODY" >> "$OUT/tipos.txt"
done < "$OUT/amostra.txt"
{ printf 'codigo\tstatus\tocorrencias\tultima_ok\tcrescente\ttempo\n'; cat "$OUT/detalhes.tsv"; } | column -t -s $'\t' | sed 's/^/    /'
echo "  tipos de ocorrência vistos:"
sort "$OUT/tipos.txt" | uniq -c | sort -rn | sed 's/^/    /'

# ============================================================================
titulo "4. Endpoints alternativos (somente GET)"
# ============================================================================
{ printf '%s\n' /v1/entregas "/v2/entregas/$COD/ocorrencias" /openapi.json
  sed 's#^/api/_##' "$B/endpoints.txt" | grep -vE '[$\{]|^/auth/'; } | sort -u > "$OUT/candidatos.txt"
while read -r e; do
  api_get "alt $e" "$e"
  linha "  GET $e" "$(st) $([[ $STATUS == 200 ]] && jc 'if type == "object" then keys else type end' | head -c 160 || seguro 100)"
done < "$OUT/candidatos.txt"

# ============================================================================
titulo "5. Varredura completa (ordenar=-criado_em, por_pagina=$MAX_PP)"
# ============================================================================
: > "$OUT/varredura.jsonl"; PERDIDAS=(); TOTAL_INI="?"; TP=1; pg=1; INICIO=$(date +%s)
while (( pg <= TP )); do
  api_get "varredura p$pg" /v2/entregas ordenar=-criado_em "por_pagina=$MAX_PP" "pagina=$pg"
  if [[ "$STATUS" == 200 ]]; then
    (( pg == 1 )) && { TOTAL_INI=$(j .total); TP=$(j .total_paginas); [[ "$TP" =~ ^[0-9]+$ ]] || TP=1; }
    jq -c '.itens[]' "$BODY" >> "$OUT/varredura.jsonl"
  else
    PERDIDAS+=("$pg")
  fi
  pg=$((pg + 1))
done
DURACAO=$(( $(date +%s) - INICIO ))
api_get "total pós-varredura" /v2/entregas por_pagina=1
linha "páginas / perdidas" "$TP / ${#PERDIDAS[@]} ${PERDIDAS[*]:-}"
linha "duração" "${DURACAO}s"
linha "total no início / no fim" "$TOTAL_INI / $(j .total)"
linha "itens lidos / códigos únicos" "$(wc -l < "$OUT/varredura.jsonl") / $(jq -r .codigo_rastreio "$OUT/varredura.jsonl" | sort -u | wc -l)"
linha "status (códigos únicos)" "$(jq -rs 'unique_by(.codigo_rastreio)[].status' "$OUT/varredura.jsonl" | contagem)"
api_get "resumo pós-varredura" /v2/painel/resumo
linha "status segundo o resumo" "$(j '.por_status | to_entries | sort_by(-.value) | map("\(.value)×\(.key)") | join("  ")')"
linha "criado_em mais antigo / mais recente" "$(jq -rs 'map(.criado_em) | "\(min) / \(max)"' "$OUT/varredura.jsonl")"
echo "  perfil dos campos (para dimensionar o banco):"
jq -rs 'unique_by(.codigo_rastreio)
  | [.[] | paths(type != "object" and type != "array") as $p | {k: ($p | map(tostring) | join(".")), v: getpath($p)}]
  | group_by(.k)[]
  | [ .[0].k,
      (map(.v | type) | unique | join(",")),
      (map(select(.v == null)) | length),
      (map(.v) | unique | length | if . > 999 then ">999" else tostring end),
      (map(select(.v | type == "string") | .v | length) | if length > 0 then "\(min)-\(max)" else "-" end),
      (map(select(.v | type == "number") | .v) | if length > 0 then "\(min) .. \(max)" else "-" end) ]
  | @tsv' "$OUT/varredura.jsonl" \
  | { printf 'campo\ttipos\tnulos\tdistintos\ttamanho\tvalores\n'; cat; } | column -t -s $'\t' | sed 's/^/    /'

# ============================================================================
titulo "6. Rate limit (para no primeiro 429, sem provocar a punição)"
# ============================================================================
api_get "preparando janela" /v2/entregas por_pagina=1
R=$(header x-ratelimit-reset); aviso "aguardando a janela esvaziar: $(( ${R:-60} + 1 ))s"; sleep $(( ${R:-60} + 1 ))
RITMO=0; OK=0
for i in $(seq 1 60); do
  api_get "medindo limite $i" /v2/entregas por_pagina=1
  [[ "$STATUS" == 429 ]] && break
  OK=$((OK + 1))
done
linha "requisições aceitas até o 1º 429" "$OK"
linha "headers do 429" "$(grep -iE '^(retry-after|x-ratelimit)' "$HDRS" | tr -d '\r' | paste -sd' ')"
linha "corpo do 429" "$(seguro 160)"
ESPERA=$(header retry-after)
login
linha "login durante o bloqueio" "$(st)"
api_get "token novo durante o bloqueio" /v2/entregas por_pagina=1
linha "token novo durante o bloqueio" "$(st)  (200 = limite por sessão; 429 = por conta/IP)"
RITMO=1
sleep "${ESPERA:-2}"
api_get "após o Retry-After" /v2/entregas por_pagina=1
linha "após aguardar o Retry-After (${ESPERA:-?}s)" "$(st) $(grep -i '^x-ratelimit' "$HDRS" | tr -d '\r' | paste -sd' ')"

# ============================================================================
titulo "7. Consolidado"
# ============================================================================
linha "requisições registradas" "$(wc -l < "$LOG")"
linha "por status HTTP (000 = falha de rede)" "$(cut -f2 "$LOG" | contagem)"
echo "  5xx e falhas de rede (cada uma foi repetida até 2x):"
awk -F'\t' '$2 ~ /^(5|000)/ {printf "    #%s %s %ss %s\n", $1, $2, $3, $4}' "$LOG"
linha "429 fora da medição do limite" "$(awk -F'\t' '$2 == 429 && $4 !~ /medindo|bloqueio/' "$LOG" | wc -l)"
linha "tempo das respostas 2xx" "$(awk -F'\t' '$2 ~ /^2/ {s += $3; n++; if ($3 > m) m = $3} END {if (n) printf "média %.3fs, máx %.3fs (%d requisições)", s / n, m, n}' "$LOG")"
linha "respostas brutas em" "$OUT"
