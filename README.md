# BasicDOS

![Banner](banner.png)

![Python](https://img.shields.io/badge/python-3.10+-blue)
![HTTPS](https://img.shields.io/badge/protocol-HTTP%20%7C%20HTTPS-brightgreen)
![UI](https://img.shields.io/badge/UI-Rich-magenta)
![License](https://img.shields.io/badge/license-MIT-yellow)

Motor de alta performance para testes de carga **HTTP/HTTPS** em Python com pool de ligações keep-alive (`urllib3.PoolManager` + `ThreadPoolExecutor`), fase de warmup, painel em tempo real com **`rich`** e exportação de relatórios em **JSON** e **CSV**.

---

## Funcionalidades

- **Alta Performance em HTTP & HTTPS**: Utiliza `urllib3.PoolManager` com reutilização de sockets/TLS (`Connection: keep-alive`) e streaming de chunks sem buffer em RAM, separado da thread da UI para nunca travar o painel.
- **Métricas Completas em Tempo Real (`rich`)**: Total de pedidos, breakdown exato por código HTTP (`status_codes`), `2xx / 3xx / 4xx / 5xx`, timeouts, falhas de ligação/TLS, volume transferido (`MB` e `MB/s`), RPS atual, latência **`min / avg / stdev / max`**, percentis **`p50 / p95 / p99`** e **histograma visual de latência**.
- **Controlo de Carga & Fiabilidade**: Concorrência configurável (`1`–`200`), número exato de pedidos (`-n` com `RequestBudget`), duração (`-d`), `--warmup`, `--ramp-up`, `--max-rps`, `--respect-retry-after` e **circuit breaker** automático (`--max-consecutive-errors`).
- **Autenticação, Perfis JSON & Relatórios**: Suporte a `--config perfil.json`, `--bearer`, `--basic-auth`, `-H`, `--data` / `--data-file`, e exportação em **JSON (`-o`)**, **CSV (`--csv`)** e **HTML autónomo (`--html`)**.
- **Modo Interativo + CLI / CI (`--quiet` & `--max-error-rate`)**: Corre `python main.py` para usar o menu numerado, ou integra em pipelines CI com saída JSON e verificação de SLO.

---

## Instalação

```bash
# Clonar o repositório
git clone https://github.com/YannickSaiegh/BasicDOS.git
cd BasicDOS

# (Opcional) Criar e ativar ambiente virtual
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

# Como Instalar dependências
pip install -r requirements.txt
```

---

## Utilização

### 1. Modo Interativo

```bash
python main.py
```

### 2. Modo Linha de Comandos (CLI)

**Teste HTTPS durante 30 segundos com 100 workers e 3s de warmup:**

```bash
python main.py https://meu-servidor.local/health -c 100 --warmup 3 -d 30
```

**Teste autenticado com Bearer token, payload de ficheiro, modo silencioso e exportação CSV + JSON:**

```bash
python main.py https://api.meu-servidor.local/events \
  -m POST \
  -c 50 \
  -n 5000 \
  --max-rps 300 \
  --bearer "MEU_TOKEN" \
  -H "Content-Type: application/json" \
  --data-file payload.json \
  --quiet \
  -o load_report.json \
  --csv load_report.csv
```

### Opções Disponíveis

| Flag | Descrição | Padrão |
| :--- | :--- | :--- |
| `url` | URL alvo (se omitires esquema, usa `https://`) | *(interativo)* |
| `--config` | Carregar perfil de benchmark a partir de ficheiro JSON | `None` |
| `-m`, `--method` | Método HTTP (`GET`, `POST`, `PUT`, `DELETE`, `HEAD`) | `GET` |
| `-c`, `--concurrency` | Workers simultâneos no pool keep-alive (`1`–`200`) | `50` |
| `-n`, `--requests` | Número total exato de pedidos (`0` = sem limite fixo) | `0` |
| `-t`, `--timeout` | Timeout de leitura por pedido em segundos | `5.0` |
| `--connect-timeout` | Timeout de ligação TCP/TLS em segundos | `= -t` |
| `-d`, `--duration` | Duração máxima em segundos (`0` = até `Ctrl+C`) | `0.0` |
| `--warmup` | Duração de aquecimento em segundos antes de medir | `0.0` |
| `--ramp-up` | Arranque gradual dos workers em segundos | `0.0` |
| `--max-rps` | Limite global aproximado de RPS (`0` = sem limite) | `0.0` |
| `--apdex-t` | Limiar `T` (ms) para cálculo do índice Apdex | `200.0` |
| `--expect-status` | Código HTTP esperado para validação funcional | `None` |
| `--expect-text` | Substring obrigatória esperada no corpo da resposta | `None` |
| `--skip-preflight` | Ignorar sonda inicial de diagnóstico pre-flight | `False` |
| `--respect-retry-after` | Pausar automaticamente em respostas `429/503` com `Retry-After` | `False` |
| `--max-error-rate` | Limite de taxa de erro (`0-100%`) para CI (código de saída `2`) | `None` |
| `-H`, `--header` | Cabeçalho extra no formato `Chave:Valor` (repetível) | `[]` |
| `-b`, `--cookie` | Cookie `nome=valor` para cabeçalho `Cookie` (repetível) | `[]` |
| `--bearer` | Token Bearer para cabeçalho `Authorization` | `None` |
| `--basic-auth` | Credenciais Basic Auth (`utilizador:password`) | `None` |
| `--data` | Corpo do pedido HTTP | `None` |
| `--data-file` | Caminho de ficheiro para carregar o corpo do pedido | `None` |
| `--follow-redirects` | Seguir redirecionamentos (`301/302/307`) | `False` |
| `--insecure` | Desativar validação SSL/TLS (apenas testes locais) | `False` |
| `-q`, `--quiet` | Modo silencioso sem painel interativo (saída JSON) | `False` |
| `--compare` | Comparar resultados com um relatório JSON anterior (baseline) | `None` |
| `-o`, `--output` | Guardar resumo final em ficheiro JSON | `None` |
| `--csv` | Guardar/anexar resumo final em ficheiro CSV | `None` |
| `--html` | Guardar relatório visual autónomo em HTML | `None` |
| `--markdown` | Guardar relatório em formato Markdown (`.md`) | `None` |

---

## Testes

```bash
pip install pytest
pytest
```

---

## Aviso Legal

Este projeto destina-se **exclusivamente a fins educativos, benchmarking e testes de carga autorizados** em sistemas próprios ou com permissão explícita. O uso não autorizado contra sistemas de terceiros é ilegal.

---

## Licença

Distribuído sob a licença **MIT**. Consulte [LICENSE](LICENSE) para mais detalhes.

---

**Made by TrionixDev**
