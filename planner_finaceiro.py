# -*- coding: utf-8 -*-
"""
Planner Financeiro Pessoal - PRO (CustomTkinter) v18.2.1

Correções V18.2.1:
- CORREÇÃO DATABASE LOCKED: Sistema de conexão melhorado
- CORREÇÃO ABA RECORRENTES: Layout, máscaras, português e cálculo de totais
- CORREÇÃO CRIAÇÃO DE CONTAS: Problema de duplicação resolvido
- MELHORIA LAYOUT: Sidebar aumentada, cartões de crédito ajustados
- CORREÇÃO LOGS: Sistema de logs funcionando
"""

import os, sys, re, sqlite3, json, tempfile
from datetime import datetime, date, timedelta
import calendar
import threading
import pandas as pd
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk
import self
from PIL import Image  # Requer: pip install pillow
os.environ['CTK_FAST_LOAD'] = '1'  # Acelera CustomTkinter

import tkinter.font as tkfont  # <--- Adicione esta linha no topo, junto aos imports
# --- Imports para Gráfico e PDF ---
try:
    import matplotlib

    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    import matplotlib.patches as mpatches

    matplotlib.rcParams['text.color'] = 'white'
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

try:
    import PyPDF2  # Requer: pip install pypdf2

    HAS_PYPDF2 = True
except ImportError:
    print("Aviso: PyPDF2 não instalado. Importação de PDF não funcionará.")
    print("Execute: pip install pypdf2")
    HAS_PYPDF2 = False


# ===== CONFIGURAÇÕES DE FONTES =====
FONT_FAMILY_PRIMARY = "Segoe UI"  # Windows moderno
FONT_FAMILY_SECONDARY = "Arial"   # Fallback
FONT_FAMILY_MONOSPACE = "Consolas" # Para dados tabulares

# Tamanhos de fonte
FONT_SIZE_XL = 18
FONT_SIZE_LG = 16
FONT_SIZE_MD = 14
FONT_SIZE_SM = 12
FONT_SIZE_XS = 11

# Pesos de fonte
FONT_WEIGHT_BOLD = "bold"
FONT_WEIGHT_SEMIBOLD = "normal"  # CustomTkinter não suporta semibold

# ===== Configurações Globais =====
DEFAULT_FONT_FAMILY = "Segoe UI"
APP_NAME = "MF Financier"
APP_VERSION = "18.2.1"  # <--- Versão atualizada
COLOR_INCOME = "#2ECC71"
COLOR_EXPENSE = "#E74C3C"
COLOR_NEUTRAL = "#3498DB"
COLOR_WARN = "#F39C12"


def app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DB_DIR = os.environ.get("PLANNER_DB_DIR", app_dir())
DB_PATH = os.path.join(DB_DIR, "planner_financeiro_v2.db")
ICONS_DIR = os.path.join(app_dir(), "icons")


# ===== Cache Manager para Performance =====
class CacheManager:
    def __init__(self):
        self._cache = {}
        self._cache_ttl = {}

    def get(self, key):
        if key in self._cache and key in self._cache_ttl:
            if datetime.now() < self._cache_ttl[key]:
                return self._cache[key]
            else:
                del self._cache[key]
                del self._cache_ttl[key]
        return None

    def set(self, key, value, ttl_seconds=300):
        self._cache[key] = value
        self._cache_ttl[key] = datetime.now() + timedelta(seconds=ttl_seconds)

    def clear(self, key=None):
        if key:
            if key in self._cache:
                del self._cache[key]
            if key in self._cache_ttl:
                del self._cache_ttl[key]
        else:
            self._cache.clear()
            self._cache_ttl.clear()


# Instância global do cache
cache_manager = CacheManager()

# ===== Gemini AI Integration (Rotação Otimizada: 2.0 Flash -> 2.5 Pro) =====
import json
import os

# ===== Gemini AI Integration (Versão Melhorada) =====
class GeminiAI:
    def __init__(self):
        self.config = self.load_config()
        self.conversation_history = []
        self.last_model_used = None
        self.search_usage_count = 0
        self.total_cost_estimate = 0.0
        self._current_free_key_index = 0
        self._current_free_project_index = 0

        # Carregar modelos da configuração ou usar defaults (2.5 Flash)
        settings = self.config.get('settings', {})
        models_cfg = settings.get('models', {})

        # Padrões caso o JSON esteja vazio
        default_simple = 'gemini-2.5-flash-lite'
        default_medium = 'gemini-2.5-flash'
        default_complex = 'gemini-2.5-flash'

        self.models_by_complexity = {
            'simple': [models_cfg.get('simple', default_simple)],
            'medium': [models_cfg.get('medium', default_medium)],
            'complex': [models_cfg.get('complex', default_complex)]
        }

    def load_config(self):
        """Carrega configurações"""
        config_path = os.path.join(app_dir(), "config_api.json")

        default_config = {
            "free_tier": {
                "gemini_api_keys": ["", "", ""],
                "project_ids": ["", "", ""]
            },
            "premium_tier": {
                "gemini_api_keys": ["", "", ""],
                "project_ids": ["", "", ""]
            },
            "settings": {
                "auto_rotate_keys": True,
                "max_search_queries_per_day": 10,
                "search_cost_warning": True,
                "models": {
                    "simple": "gemini-2.5-flash-lite",
                    "medium": "gemini-2.5-flash",
                    "complex": "gemini-2.5-flash"
                }
            }
        }

        if not os.path.exists(config_path):
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, indent=2)
            return default_config

        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Erro ao carregar config: {e}")
            return default_config

    def get_api_config(self, use_search=False):
        """Seleciona configuração API com rotação de chaves"""
        if use_search:
            # Usar tier premium para search
            premium_config = self.config.get('premium_tier', {})
            premium_keys = premium_config.get('gemini_api_keys', [])
            premium_projects = premium_config.get('project_ids', [])

            if not premium_keys or not premium_keys[0]:
                raise Exception(
                    "🔍 CHAVE PREMIUM NECESSÁRIA\n\nPara buscas web, configure pelo menos uma chave premium no arquivo config_api.json")

            # Usa primeira chave premium (poderia implementar rotação também)
            return premium_keys[0], premium_projects[0] if premium_projects else ""
        else:
            # Usar tier free com rotação
            free_config = self.config.get('free_tier', {})
            free_keys = free_config.get('gemini_api_keys', [])
            free_projects = free_config.get('project_ids', [])

            # Filtra chaves válidas
            valid_keys = [k for k in free_keys if k and k.strip()]
            valid_projects = [p for p in free_projects if p and p.strip()]

            if not valid_keys:
                # Fallback para premium se free não existir
                premium_config = self.config.get('premium_tier', {})
                premium_keys = premium_config.get('gemini_api_keys', [])
                if premium_keys and premium_keys[0]:
                    return premium_keys[0], premium_config.get('project_ids', [''])[0]
                raise Exception("Nenhuma chave API configurada")

            # Rotação de chaves free
            key = valid_keys[self._current_free_key_index % len(valid_keys)]
            project = valid_projects[self._current_free_project_index % len(valid_projects)] if valid_projects else ""

            self._current_free_key_index = (self._current_free_key_index + 1) % len(valid_keys)
            if valid_projects:
                self._current_free_project_index = (self._current_free_project_index + 1) % len(valid_projects)

            return key, project

    def needs_web_search(self, prompt):
        """Analisa se realmente precisa de busca web"""
        prompt_lower = prompt.lower()

        # Não precisa de search
        no_search = ['meus gastos', 'minhas transações', 'categorizar', 'classificar',
                     'resumo financeiro', 'orçamento', 'planejamento', 'analisar',
                     'sugerir orçamento', 'meus dados', 'histórico', 'relatório',
                     'dashboard', 'perfil', 'contas a vencer', 'parcelas']

        # Precisa de search
        needs_search = ['cotação', 'preço atual', 'fipe', 'selic', 'inflação',
                        'dólar hoje', 'bitcoin', 'notícias', 'mercado', 'pesquisar',
                        'comparar preços', 'onde comprar', 'melhor preço', 'valor de',
                        'quanto custa', 'opinião sobre', 'análise de mercado']

        if any(k in prompt_lower for k in no_search):
            return False
        if any(k in prompt_lower for k in needs_search):
            return True
        return False

    def generate_content(self, prompt, use_search=False, conversation_context=None):
        """
        Gera conteúdo com sistema inteligente de chaves API
        """
        try:
            # Decide se realmente precisa de search
            actual_search = use_search if use_search else self.needs_web_search(prompt)
            api_key, project_id = self.get_api_config(actual_search)
        except Exception as e:
            return f"⚠️ **ERRO DE CONFIGURAÇÃO**\n\n{str(e)}\n\nPor favor, edite o arquivo `config_api.json` e configure as chaves apropriadas."

        if not api_key:
            return "⚠️ **ERRO DE CONFIGURAÇÃO**\n\nNenhuma chave de API configurada.\n\nPor favor, edite o arquivo `config_api.json` e adicione suas chaves do Google AI Studio."

        try:
            import google.generativeai as genai
            from google.generativeai.types import HarmCategory, HarmBlockThreshold
            from google.api_core.exceptions import ResourceExhausted, NotFound, InvalidArgument

            genai.configure(api_key=api_key)

            # Configurações de segurança
            safety_settings = {
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
            }

            # Analisar complexidade
            complexity = self.assess_complexity(prompt)
            models_to_try = self.models_by_complexity[complexity]

            print(
                f"🔍 Complexidade: {complexity} | Search: {actual_search} | API: {'PREMIUM' if actual_search else 'FREE'}")

            # Construir contexto
            full_prompt = self.build_conversation_context(prompt, conversation_context)

            last_error = None

            for model_name in models_to_try:
                try:
                    generation_config = {
                        "temperature": 0.7 if complexity == 'complex' else 0.3,
                        "top_p": 0.8,
                        "top_k": 40,
                    }

                    model = genai.GenerativeModel(
                        model_name,
                        generation_config=generation_config,
                        safety_settings=safety_settings
                    )

                    # Fazer a chamada
                    response = model.generate_content(full_prompt)

                    if response.text:
                        self.last_model_used = model_name

                        # Calcular custo estimado
                        cost = self.estimate_cost(len(prompt), len(response.text), actual_search)
                        self.total_cost_estimate += cost

                        if actual_search:
                            self.search_usage_count += 1
                            print(f"✅ Modelo: {model_name} | Search: SIM | Custo: R$ {cost:.4f}")
                        else:
                            print(f"✅ Modelo: {model_name} | Search: NÃO | Custo: R$ {cost:.4f}")

                        # Atualizar histórico
                        self.update_conversation_history(prompt, response.text)

                        return self.add_cost_info(response.text, cost, actual_search)

                except ResourceExhausted as e:
                    print(f"⚠️ Cota excedida no {model_name}. Tentando próximo...")

                    # Tentar fallback para free tier se estava usando premium
                    if actual_search and self.config.get('settings', {}).get('use_search_fallback', True):
                        print("🔄 Tentando fallback para free tier...")
                        return self.generate_content(prompt, use_search=False,
                                                     conversation_context=conversation_context)

                    last_error = f"Cota excedida ({model_name})"
                    continue

                except (NotFound, InvalidArgument) as e:
                    print(f"⚠️ Modelo {model_name} não disponível: {e}")
                    continue

                except Exception as e:
                    print(f"❌ Erro no {model_name}: {e}")
                    last_error = str(e)
                    continue

            return f"❌ Erro: Todos os modelos falharam.\nÚltimo erro: {last_error}"

        except Exception as e:
            return f"❌ Erro crítico: {str(e)}"

    def assess_complexity(self, prompt):
        """Analisa a complexidade da pergunta para escolher o modelo ideal"""
        prompt_lower = prompt.lower()

        complex_keywords = ['analise', 'análise', 'resumo financeiro', 'planejamento', 'orçamento',
                            'investimento', 'projeção', 'simulação', 'comparação', 'estratégia']

        medium_keywords = ['categorizar', 'classificar', 'explicar', 'como funciona', 'dicas',
                           'sugestões', 'recomendações', 'melhorar', 'otimizar']

        if any(keyword in prompt_lower for keyword in complex_keywords):
            return 'complex'
        elif any(keyword in prompt_lower for keyword in medium_keywords):
            return 'medium'
        else:
            return 'simple'

    def build_conversation_context(self, current_prompt, conversation_context):
        """Constrói o contexto completo da conversa"""
        context_parts = []

        # Adicionar contexto financeiro se disponível
        if conversation_context:
            context_parts.append("CONTEXTO FINANCEIRO DO USUÁRIO:")
            context_parts.append(str(conversation_context))
            context_parts.append("")

        # Adicionar histórico da conversa (últimas 3 trocas)
        if self.conversation_history:
            context_parts.append("HISTÓRICO DA CONVERSA:")
            for user_msg, assistant_msg in self.conversation_history[-3:]:
                context_parts.append(f"Usuário: {user_msg}")
                context_parts.append(f"Assistente: {assistant_msg}")
            context_parts.append("")

        context_parts.append(f"PERGUNTA ATUAL: {current_prompt}")
        context_parts.append("RESPONDA como um assistente financeiro útil:")

        return "\n".join(context_parts)

    def update_conversation_history(self, user_message, assistant_response):
        """Atualiza o histórico da conversa"""
        self.conversation_history.append((user_message, assistant_response))

        # Manter apenas as últimas 5 interações
        if len(self.conversation_history) > 5:
            self.conversation_history = self.conversation_history[-5:]

    def estimate_cost(self, input_tokens, output_tokens, use_search=False):
        """Estima custo baseado no uso (valores aproximados)"""
        # Preços aproximados por 1M tokens (USD)
        input_cost_per_million = 0.075  # $0.075 por 1M tokens input
        output_cost_per_million = 0.30  # $0.30 por 1M tokens output
        search_cost_per_call = 0.20  # $0.20 por chamada com search

        # Converter tokens para custo (aproximação)
        input_cost = (input_tokens / 1000000) * input_cost_per_million
        output_cost = (output_tokens / 1000000) * output_cost_per_million
        search_cost = search_cost_per_call if use_search else 0

        # Converter para Reais (aproximação)
        usd_to_brl = 5.0
        total_cost_usd = input_cost + output_cost + search_cost
        total_cost_brl = total_cost_usd * usd_to_brl

        return total_cost_brl

    def add_cost_info(self, text, cost, used_search):
        """Adiciona informação de custo à resposta"""
        settings = self.config.get('settings', {})

        if settings.get('search_cost_warning', True) and used_search:
            cost_info = f"\n\n💸 **INFO DE CUSTO:** Busca web utilizada | Custo estimado: R$ {cost:.4f}"

            # Adicionar aviso se atingiu limite
            max_searches = settings.get('max_search_queries_per_day', 10)
            if self.search_usage_count >= max_searches:
                cost_info += f"\n⚠️ **ALERTA:** {self.search_usage_count}/{max_searches} buscas hoje"

            return text + cost_info

        return text

    def clear_conversation_history(self):
        """Limpa o histórico da conversa"""
        self.conversation_history = []
        self.search_usage_count = 0
        self.total_cost_estimate = 0.0

    def categorize_transactions(self, transactions, categories_kv):
        """
        Função auxiliar para categorizar transações usando a IA (Modo JSON).
        Recebe uma lista de transações e um dict de categorias {nome: id}.
        Retorna uma lista com as sugestões.
        """
        if not transactions:
            return []

        # Preparar lista de categorias para o prompt
        cat_list = ", ".join(categories_kv.keys())

        # Prompt específico para classificação em lote
        prompt = f"""
        Atue como um contador especialista. Classifique as transações abaixo.

        LISTA DE CATEGORIAS DISPONÍVEIS:
        [{cat_list}]

        REGRAS:
        1. Use APENAS categorias da lista acima.
        2. Se não tiver certeza ou não se encaixar, use "Outros" ou "Desconhecido".
        3. Analise a descrição e o valor.

        TRANSAÇÕES PARA CLASSIFICAR:
        {json.dumps(transactions, default=str, indent=2)}

        RESPONDA APENAS UM JSON VÁLIDO NO SEGUINTE FORMATO (sem markdown):
        [
          {{"id": ID_DA_TRANSACAO, "category_name": "NOME_DA_CATEGORIA_ESCOLHIDA"}},
          ...
        ]
        """

        try:
            # 1. Configurar API
            # Usa False para search para economizar e ser mais rápido
            api_key, _ = self.get_api_config(use_search=False)

            import google.generativeai as genai
            genai.configure(api_key=api_key)

            # 2. Escolher Modelo
            # Usa o modelo 'simple' definido na configuração para economizar tokens
            model_name = self.models_by_complexity['simple'][0]

            # 3. Configuração para forçar JSON (Crucial para não quebrar o parser)
            generation_config = {
                "temperature": 0.1,  # Baixa criatividade para ser preciso
                "response_mime_type": "application/json"
            }

            model = genai.GenerativeModel(model_name, generation_config=generation_config)

            # 4. Executar
            print(f"🤖 IA Categorizando {len(transactions)} itens com {model_name}...")
            response = model.generate_content(prompt)

            if response.text:
                # Limpeza extra caso a IA mande ```json ... ``` mesmo com mime_type configurado
                clean_text = response.text.replace("```json", "").replace("```", "").strip()
                return json.loads(clean_text)

            return []

        except Exception as e:
            print(f"❌ Erro na categorização IA: {e}")
            # Em caso de erro, retorna lista vazia para não travar o programa
            return []

# ===== Utils =====
def parse_date_any(s: str, default_to_today=False) -> str:
    s = str(s).strip()
    fmts = ["%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"]
    for f in fmts:
        try:
            return datetime.strptime(s, f).date().isoformat()
        except:
            pass
    if default_to_today:
        return date.today().isoformat()
    return None


def norm_decimal_br_to_float(s: str) -> float:
    if s is None:
        return 0.0
    s = str(s).strip().replace("R$", "")

    # Detecção inteligente: Se tem ponto e NÃO tem vírgula, é formato US (ex: -1428.58)
    if "." in s and "," not in s:
        try:
            return float(s)
        except:
            return 0.0

    # Padrão Brasileiro (ex: 1.428,58)
    s = s.replace(".", "")  # Remove milhar
    s = s.replace(",", ".")  # Troca vírgula decimal por ponto
    try:
        return float(s)
    except:
        # Tenta capturar números via regex se houver sujeira
        import re
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else 0.0


def format_brl(amount: float) -> str:
    return f"R$ {amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def to_int_safe(s, default=None):
    try:
        return int(float(s))  # Converte de 10.0 para 10
    except (ValueError, TypeError):
        return default


def add_months(sourcedate, months):
    """Adiciona meses a uma data, lidando com fim de mês."""
    month = sourcedate.month - 1 + months
    year = sourcedate.year + month // 12
    month = month % 12 + 1
    day = min(sourcedate.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def format_month_year(month_year_str):
    """Converte AAAA-MM para MM/AAAA"""
    try:
        year, month = month_year_str.split('-')
        return f"{month}/{year}"
    except:
        return month_year_str


# ===== DB / Schema (V3 - Com Parcelas, Perfil e Novas Tabelas) =====
SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS accounts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    type            TEXT CHECK(type IN ('corrente','poupança','cartão_credito','outro')) NOT NULL DEFAULT 'corrente',
    institution     TEXT,
    currency        TEXT NOT NULL DEFAULT 'BRL',
    opening_balance REAL NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    card_limit      REAL DEFAULT 0,
    invoice_close_day INTEGER,
    invoice_due_day   INTEGER,
    Usuario         TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_name ON accounts(name);

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    parent_id   INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    kind        TEXT CHECK(kind IN ('income','expense','transfer','unknown')) NOT NULL DEFAULT 'unknown',
    Usuario     TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_categories_name ON categories(name);

CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id      INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    posted_date     TEXT NOT NULL,
    value_date      TEXT,
    amount          REAL NOT NULL,
    currency        TEXT NOT NULL DEFAULT 'BRL',
    description     TEXT NOT NULL,
    raw_type        TEXT,
    doc_number      TEXT,
    counterparty    TEXT,
    category_id     INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    invoice_date    TEXT,
    installment_id  INTEGER,
    imported_from   TEXT,
    external_id     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    Usuario         TEXT
);

CREATE INDEX IF NOT EXISTS idx_tx_account_date ON transactions(account_id, posted_date);
CREATE INDEX IF NOT EXISTS idx_tx_invoice_date ON transactions(account_id, invoice_date);

CREATE TABLE IF NOT EXISTS installments (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    base_transaction_id INTEGER REFERENCES transactions(id) ON DELETE CASCADE,
    account_id          INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    description         TEXT NOT NULL,
    category_id         INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    due_date            TEXT NOT NULL,
    amount              REAL NOT NULL,
    current_installment INTEGER NOT NULL,
    total_installments  INTEGER NOT NULL,
    is_paid             BOOLEAN NOT NULL DEFAULT 0,
    Usuario             TEXT
);

CREATE INDEX IF NOT EXISTS idx_installments_due_date ON installments(account_id, due_date, is_paid);

CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT,
    email TEXT,
    telefone TEXT,
    cpf TEXT,
    data_nascimento TEXT,
    endereco TEXT,
    cidade TEXT,
    estado TEXT,
    cep TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS recurring_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    amount REAL NOT NULL,
    type TEXT CHECK(type IN ('income', 'expense')) NOT NULL,
    frequency TEXT CHECK(frequency IN ('monthly', 'weekly', 'yearly', 'daily')) NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    category_id INTEGER REFERENCES categories(id),
    account_id INTEGER REFERENCES accounts(id),
    next_due_date TEXT,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    Usuario TEXT
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL DEFAULT (datetime('now')),
    activity_type TEXT NOT NULL,
    description TEXT NOT NULL,
    details TEXT,
    Usuario TEXT
);

CREATE TABLE IF NOT EXISTS expense_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT, 
    name TEXT UNIQUE NOT NULL, 
    priority INTEGER NOT NULL DEFAULT 3, 
    Usuario TEXT
);

CREATE TABLE IF NOT EXISTS income_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT, 
    name TEXT UNIQUE NOT NULL, 
    Usuario TEXT
);

CREATE TABLE IF NOT EXISTS wishlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT, 
    title TEXT NOT NULL, 
    priority INTEGER NOT NULL DEFAULT 3,
    target_amount REAL NOT NULL DEFAULT 0, 
    due_date TEXT, 
    category TEXT, 
    status TEXT NOT NULL DEFAULT 'planejado', 
    Usuario TEXT
);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, 
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    month_year TEXT NOT NULL,
    amount REAL NOT NULL,
    Usuario TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_budget_cat_month ON budgets(category_id, month_year);

-- Inserir categorias padrão
INSERT OR IGNORE INTO categories(name, parent_id, kind, Usuario) VALUES
    ('Salários', NULL, 'income', 'default'), 
    ('Rendimentos', NULL, 'income', 'default'),
    ('Moradia', NULL, 'expense', 'default'), 
    ('Alimentação', NULL, 'expense', 'default'),
    ('Transporte', NULL, 'expense', 'default'), 
    ('Saúde', NULL, 'expense', 'default'),
    ('Educação', NULL, 'expense', 'default'), 
    ('Lazer', NULL, 'expense', 'default'),
    ('Tarifas Bancárias', NULL, 'expense', 'default'), 
    ('Impostos/Taxas', NULL, 'expense', 'default'),
    ('Transferência', NULL, 'transfer', 'default'), 
    ('Pagamento de Fatura', NULL, 'transfer', 'default'),
    ('Ajuste de Saldo', NULL, 'unknown', 'default'), 
    ('Desconhecido', NULL, 'unknown', 'default');

-- Inserir tipos de despesa padrão
INSERT OR IGNORE INTO expense_types(name, priority, Usuario) VALUES 
    ('Essencial', 1, 'default'), 
    ('Importante', 2, 'default'), 
    ('Flexível', 3, 'default'), 
    ('Supérfluo', 4, 'default');

-- Inserir tipos de receita padrão
INSERT OR IGNORE INTO income_types(name, Usuario) VALUES 
    ('Salário', 'default'), 
    ('Pró-Labore', 'default'), 
    ('Rendimentos Financeiros', 'default'), 
    ('Serviços', 'default');
"""


def get_conn():
    os.makedirs(DB_DIR, exist_ok=True)

    # Configurações para prevenir database locked
    conn = sqlite3.connect(
        DB_PATH,
        timeout=30.0,
        check_same_thread=False,
        isolation_level=None  # Modo autocommit
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # Melhor performance para múltiplas conexões
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")  # 30 segundos de timeout

    # Verificar se as tabelas existem antes de executar o schema
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='accounts'")
    table_exists = cursor.fetchone()

    if not table_exists:
        try:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
        except Exception as e:
            print(f"Erro ao criar schema: {e}")
            conn.rollback()

    return conn


# ===== Importadores (V18.2 - Sistema de Parcelas Melhorado) =====
class ImporterTools:
    def __init__(self):
        self.category_name_id_map = None
        self.category_keyword_map = None
        self.default_unknown_id = None

    def clean_description(self, desc):
        """Limpa e formata a descrição removendo espaços extras"""
        if not desc:
            return desc
        # Remove múltiplos espaços e quebras de linha
        desc = re.sub(r'\s+', ' ', desc.strip())
        return desc

    def get_category_map(self, conn):
        if self.category_name_id_map is not None:
            return
        self.category_name_id_map = {}
        for row in conn.execute("SELECT id, name FROM categories"):
            self.category_name_id_map[row['name'].lower()] = row['id']

        # MAPA EXPANDIDO COM SEU EXTRATO
        keyword_map_to_name = {
            'Alimentação': [
                'ifood', 'restaurante', 'delivery', 'lanche', 'mercado', 'compras',
                'supermercado', 'super', 'padaria', 'jantinha', 'quentinha', 'bar',
                'abs eventos', 'subway', 'pizzaria', 'açai', 'sorvete', 'bistrô',
                'atacado', 'atacadao', 'frios', 'carnes', 'verdurao', 'chiquinho'
            ],
            'Transporte': [
                'uber', '99', 'posto', 'gasolina', 'combustivel', 'estacionamento',
                'pedagio', 'trip', 'corrida', 'farias', 'bora la', 'appittalo',
                'auto posto', 'autozone', 'taxi', 'carro'
            ],
            'Saúde': [
                'farmacia', 'droga', 'farma', 'medico', 'hospital', 'plano de saude',
                'drogasil', 'rdsaude', 'unimed', 'laboratorio'
            ],
            'Lazer': [
                'netflix', 'spotify', 'cinema', 'show', 'festa', 'jogo', 'steam',
                'bet', 'aposta', 'veloci', 'club', 'barber', 'barbearia'
            ],
            'Moradia': [
                'aluguel', 'condominio', 'iptu', 'luz', 'energia', 'agua', 'internet',
                'claro', 'vivo', 'tim', 'oi', 'equatorial', 'saneago', 'enel'
            ],
            'Vestuário': [
                'roupas', 'calcados', 'vestuario', 'carlota', 'flavio', 'moda',
                'stilo', 'confec'
            ],
            'Educação': [
                'escola', 'colegio', 'faculdade', 'ensino', 'curso', 'udemy',
                'alura', 'formacao', 'centro de ensino'
            ],
            'Serviços': [
                'servicos', 'microsoft', 'advogado', 'jusbrasil', 'apple.com/bill',
                'google', 'aws', 'contabilidade', 'contador'
            ],
            'Tarifas Bancárias': [
                'tar.', 'iof', 'multa', 'juros', 'anuidade', 'encargos', 'pacote de servicos'
            ],
            'Salários': [
                'salario', 'pagamento', 'remuneracao', 'pro-labore', 'proventos'
            ],
            'Transferência': [
                'transf', 'transferencia', 'ted', 'doc'
                # REMOVI 'pix' DAQUI PARA EVITAR O ERRO
            ],
            'Pagamento de Fatura': [
                'pagamento de fatura', 'pgto debito conta', 'pgto cartao', 'fatura'
            ]
        }

        self.category_keyword_map = {}
        for cat_name, keywords in keyword_map_to_name.items():
            cat_id = self.category_name_id_map.get(cat_name.lower())
            if cat_id:
                for keyword in keywords:
                    self.category_keyword_map[keyword] = cat_id

        self.default_unknown_id = self.category_name_id_map.get('desconhecido')

    def guess_category_id(self, description: str, conn: sqlite3.Connection):
        self.get_category_map(conn)
        desc_lower = description.lower()
        for keyword, cat_id in self.category_keyword_map.items():
            if keyword in desc_lower:
                return cat_id
        return self.default_unknown_id


importer_tools = ImporterTools()


def read_csv_smart(path):
    import pandas as _pd
    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            return _pd.read_csv(path, sep=None, encoding=enc, engine="python")
        except UnicodeDecodeError:
            continue
        except Exception:
            pass
    return _pd.read_csv(path, sep=None, engine="python")


def upsert_account_importer(conn, name, acc_type, institution=None, usuario=None):
    cur = conn.execute("SELECT id FROM accounts WHERE name=? AND (Usuario IS NULL OR Usuario=?)", (name, usuario))
    r = cur.fetchone()
    if r: return r['id']
    cur = conn.execute("INSERT INTO accounts(name,type,institution,Usuario) VALUES (?,?,?,?)",
                       (name, acc_type, institution, usuario))
    conn.commit()
    return cur.lastrowid


def import_bb_csv(path, account_id, account_type, should_invert, usuario=None):
    """
    Importador CSV Banco do Brasil - V6 Final
    - Correção de Encoding (0xf3)
    - Pix Enviado não é mais forçado como 'Transferência'
    - Limpeza de descrições otimizada
    """
    conn = get_conn()
    importer_tools.get_category_map(conn)

    inserted = 0
    skipped = 0
    ids_created = {'transactions': [], 'installments': []}

    try:
        # 1. Tenta ler com UTF-8 (Padrão moderno)
        try:
            df = pd.read_csv(path, sep=',', quotechar='"', encoding='utf-8', engine='python')
        except UnicodeDecodeError:
            # 2. Se falhar (arquivo antigo/BB padrão), usa Latin-1
            df = pd.read_csv(path, sep=',', quotechar='"', encoding='latin-1', engine='python')

        df.columns = [c.strip().replace('"', '').lower() for c in df.columns]

        col_date = next((c for c in df.columns if c == 'data'), None)
        col_desc = next((c for c in df.columns if 'histórico' in c or 'historico' in c), None)
        col_val = next((c for c in df.columns if 'valor' in c), None)

        if not all([col_date, col_desc, col_val]):
            return (0, 0, f"Erro: Colunas não identificadas. Encontradas: {list(df.columns)}")

    except Exception as e:
        return (0, 0, f"Erro ao ler CSV: {e}")

    transactions_batch = []

    for _, row in df.iterrows():
        raw_date = str(row[col_date]).strip()
        raw_desc = str(row[col_desc]).strip()
        raw_val = str(row[col_val]).strip()

        if "Saldo Anterior" in raw_desc or "S A L D O" in raw_desc: continue

        tx_date = parse_date_any(raw_date)
        if not tx_date: continue

        amount = norm_decimal_br_to_float(raw_val)
        if amount == 0: continue

        # --- LÓGICA DE LIMPEZA E CATEGORIZAÇÃO ---
        clean_desc = raw_desc
        cat_id = None

        # Tenta extrair o nome real após data/hora (Padrão BB: "... dd/mm hh:mm DESCRIÇÃO")
        match_data = re.search(r'\d{2}/\d{2}\s+\d{2}:\d{2}\s+(.*)', raw_desc)

        if match_data:
            clean_part = match_data.group(1).strip()

            if "Pix" in raw_desc:
                # Remove ID numérico do início (ex: 57638... NOME)
                clean_part = re.sub(r'^\d+\s+', '', clean_part)

                if "Enviado" in raw_desc:
                    clean_desc = f"Pix Enviado: {clean_part}"
                    # TRUQUE: Passa SÓ O NOME (clean_part) para categorizar.
                    # Assim, a palavra "Pix" não contamina a busca, evitando "Transferência".
                    # Se o nome for "Supermercado", cairá em Alimentação.
                    # Se não reconhecer, ficará NULL (para a IA resolver).
                    cat_id = importer_tools.guess_category_id(clean_part, conn)

                elif "Recebido" in raw_desc:
                    clean_desc = f"Pix Recebido: {clean_part}"
                    # Pix recebido pode manter a lógica padrão (muitas vezes é transf mesmo ou receita)
                    cat_id = importer_tools.guess_category_id(clean_desc, conn)
                else:
                    clean_desc = f"Pix: {clean_part}"
                    cat_id = importer_tools.guess_category_id(clean_desc, conn)
            else:
                # Compras cartão / Outros
                clean_desc = clean_part
                cat_id = importer_tools.guess_category_id(clean_desc, conn)

        else:
            # Fallback para linhas que não têm o padrão de hora (Tarifas, etc)
            if "BB Rende Fácil" in raw_desc:
                clean_desc = "Aplicação/Resgate Automático BB"
                cat_id = importer_tools.category_name_id_map.get('transferência')
            else:
                cat_id = importer_tools.guess_category_id(clean_desc, conn)

        transactions_batch.append({
            'date': tx_date, 'desc': clean_desc, 'amount': amount, 'cat_id': cat_id
        })

    cur = conn.cursor()
    for tx in transactions_batch:
        exists = cur.execute("""
            SELECT id FROM transactions 
            WHERE account_id=? AND posted_date=? AND amount=? AND description=?
        """, (account_id, tx['date'], tx['amount'], tx['desc'])).fetchone()

        if not exists:
            cur.execute("""
                INSERT INTO transactions (account_id, posted_date, amount, description, raw_type, imported_from, category_id, Usuario)
                VALUES (?,?,?,?,?,?,?,?)
            """, (account_id, tx['date'], tx['amount'], tx['desc'], "BB_CSV_V6", os.path.basename(path), tx['cat_id'],
                  usuario))
            ids_created['transactions'].append(cur.lastrowid)
            inserted += 1
        else:
            skipped += 1

    conn.commit()
    conn.close()

    try:
        log_path = os.path.join(tempfile.gettempdir(), "last_import_planner.json")
        with open(log_path, 'w') as f:
            json.dump(ids_created, f)
    except:
        pass

    return (inserted, skipped, f"OK - {inserted} itens importados.")


def import_nu_csv(path, account_id, account_type, should_invert, usuario=None):
    conn = get_conn()
    try:
        df = read_csv_smart(path)
        if df.shape[1] == 1:
            df = pd.read_csv(path, sep=',', encoding='utf-8')
    except Exception as e:
        return (0, 0, f"Erro ao ler CSV: {e}")

    inserted = skipped = 0
    cols_low = {c.lower().strip(): c for c in df.columns}
    date_col = next((cols_low[k] for k in cols_low if k in ("data", "date", "time", "posted_at")), None)
    desc_col = next(
        (cols_low[k] for k in cols_low if "descrição" in k or "descricao" in k or k in ("title", "description")), None)
    amt_col = next((cols_low[k] for k in cols_low if "valor" in k or k == "amount"), None)

    if not all([date_col, desc_col, amt_col]):
        return (0, len(df), f"Colunas não identificadas: Data='{date_col}', Descrição='{desc_col}', Valor='{amt_col}'")

    importer_tools.get_category_map(conn)
    for _, row in df.iterrows():
        d = parse_date_any(row.get(date_col, ""))
        desc = str(row.get(desc_col, "")).strip()
        raw_amount = row.get(amt_col, None)
        if raw_amount is None or not d or not desc:
            skipped += 1;
            continue

        amount = norm_decimal_br_to_float(str(raw_amount))

        if should_invert:
            if amount > 0:
                amount = -amount
            elif amount < 0:
                amount = abs(amount)

        cat_id = importer_tools.guess_category_id(desc, conn)
        conn.execute("""
            INSERT INTO transactions(account_id, posted_date, amount, description, raw_type, imported_from, category_id, Usuario)
            VALUES (?,?,?,?,?,?,?,?)
        """, (account_id, d, amount, desc, "NU_CSV", os.path.basename(path), cat_id, usuario))
        inserted += 1
    conn.commit()
    conn.close()
    return (inserted, skipped, "OK")


def import_generic_pdf(path, account_id, account_type, should_invert, usuario=None):
    """V18.2: Parser de PDF CORRIGIDO para faturas Visa"""
    if not HAS_PYPDF2:
        return (0, 0, "Biblioteca PyPDF2 não instalada.")

    conn = get_conn()
    inserted = skipped = 0
    txt_all = ""
    try:
        with open(path, "rb") as f:
            r = PyPDF2.PdfReader(f)
            for page in r.pages:
                txt_all += page.extract_text() or ""
    except Exception as e:
        return (0, 0, f"Erro ao ler PDF: {e}")

    importer_tools.get_category_map(conn)

    # DEBUG: Salvar texto extraído para análise
    debug_file = os.path.join(tempfile.gettempdir(), "pdf_debug.txt")
    with open(debug_file, 'w', encoding='utf-8') as f:
        f.write(txt_all)

    # Detectar ano e mês da fatura - CORRIGIDO
    year_match = re.search(r"fatura de\s+(\w+)\s+de?\s*(\d{4})", txt_all.lower())
    month_match = re.search(r"fatura de\s+(\w+)", txt_all.lower())

    current_year = str(date.today().year)
    if year_match:
        current_year = year_match.group(2)
    else:
        # Tentar encontrar ano no vencimento
        year_match2 = re.search(r"vencimento\s+(\d{2}/\d{2})/(\d{4})", txt_all)
        if year_match2:
            current_year = year_match2.group(2)

    # Detectar data de fechamento da fatura
    close_date_match = re.search(r"fatura fechada em\s+(\d{2}/\d{2}/\d{4})", txt_all)
    if close_date_match:
        close_date_str = close_date_match.group(1)
        close_date = datetime.strptime(close_date_str, '%d/%m/%Y')
        current_year = str(close_date.year)
        print(f"DEBUG: Data de fechamento detectada: {close_date_str}")

    print(f"DEBUG: Ano detectado: {current_year}")

    payment_amounts = []
    future_installments = []
    transactions_to_insert = []

    # Dividir o texto em seções por página
    pages = re.split(r'Página \d+/\d+', txt_all)

    # Processar cada página
    for page_content in pages:
        if not page_content.strip():
            continue

        # Dividir em linhas
        lines = page_content.split('\n')

        # Procurar pela seção "Lançamentos nesta fatura"
        in_transactions_section = False

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Marcar início da seção de transações
            if "lançamentos nesta fatura" in line.lower():
                in_transactions_section = True
                continue

            # Marcar fim da seção (quando encontrar subtotal ou próxima seção)
            if "subtotal" in line.lower() or "total da fatura" in line.lower():
                in_transactions_section = False
                continue

            if not in_transactions_section:
                continue

            # Pular cabeçalhos e linhas de categoria
            skip_patterns = [
                "otavio augusto cand", "cartão 2175", "data descrição país valor",
                "saldo fatura anterior", "pagamentos/créditos", "educação", "restaurantes",
                "saúde", "serviços", "supermercados", "transporte", "vestuário", "viagens",
                "outros lançamentos", "compras parceladas"
            ]

            if any(pattern in line.lower() for pattern in skip_patterns):
                continue

            # Tentar diferentes padrões de regex para capturar transações

            # Padrão 1: Data + Descrição + BR + R$ + Valor
            pattern1 = r'(\d{2}/\d{2})\s+(.+?)\s+BR\s+R\$\s*([-]?\d{1,3}(?:\.\d{3})*,\d{2})'

            # Padrão 2: Data + Descrição + R$ + Valor (sem BR)
            pattern2 = r'(\d{2}/\d{2})\s+(.+?)\s+R\$\s*([-]?\d{1,3}(?:\.\d{3})*,\d{2})'

            # Padrão 3: Para linhas que podem estar quebradas
            pattern3 = r'(\d{2}/\d{2})\s+(.+?)\s+([-]?\d{1,3}(?:\.\d{3})*,\d{2})'

            match = None
            for pattern in [pattern1, pattern2, pattern3]:
                match = re.search(pattern, line)
                if match:
                    break

            if match:
                d_raw, desc, val_raw = match.groups()

                # Pular se for pagamento (processaremos separadamente)
                if "pgto debito conta" in desc.lower():
                    # Processar pagamento
                    d_raw_with_year = f"{d_raw}/{current_year}"
                    d = parse_date_any(d_raw_with_year)
                    amt = norm_decimal_br_to_float(val_raw)

                    if d:
                        # 1. Importar pagamento como POSITIVO (crédito)
                        payment_amounts.append({
                            'date': d,
                            'description': f"PGTO FATURA: {desc.strip()}",
                            'amount': abs(amt)
                        })

                        # 2. Criar transação NEGATIVA para "Débito Fatura Anterior"
                        transactions_to_insert.append({
                            'date': d,
                            'amount': -abs(amt),
                            'description': f"DEBITO FATURA ANTERIOR: {desc.strip()}",
                            'category': 'pagamento de fatura',
                            'type': 'debito_fatura'
                        })
                    continue

                # Processar transação normal
                d_raw_with_year = f"{d_raw}/{current_year}"
                d = parse_date_any(d_raw_with_year)
                amt = norm_decimal_br_to_float(val_raw)

                if d and desc and amt != 0:
                    # Para faturas de cartão, as despesas devem ser NEGATIVAS
                    if amt > 0:
                        amt = -amt

                    # Limpar descrição
                    clean_desc = re.sub(r'\s+', ' ', desc.strip())

                    transactions_to_insert.append({
                        'date': d,
                        'amount': amt,
                        'description': clean_desc,
                        'category': None,  # Será definido pelo guess_category_id
                        'type': 'despesa'
                    })

            # Verificar se é uma parcela
            installment_pattern = r'(\d{2}/\d{2})\s+(.+?)\s+PARC\s+(\d{1,2})/(\d{1,2})'
            installment_match = re.search(installment_pattern, line)
            if installment_match:
                d_raw, desc, current_parcel, total_parcels = installment_match.groups()

                # Encontrar o valor (pode estar na mesma linha ou próxima)
                value_match = re.search(r'R\$\s*([-]?\d{1,3}(?:\.\d{3})*,\d{2})', line)
                if value_match:
                    val_raw = value_match.group(1)

                    d_raw_with_year = f"{d_raw}/{current_year}"
                    d = parse_date_any(d_raw_with_year)
                    amt = norm_decimal_br_to_float(val_raw)
                    current_parcel = int(current_parcel)
                    total_parcels = int(total_parcels)

                    if d and amt != 0 and current_parcel <= total_parcels:
                        # Para parcelas, sempre valor NEGATIVO
                        parcel_amount = -abs(amt)

                        transactions_to_insert.append({
                            'date': d,
                            'amount': parcel_amount,
                            'description': f"{desc.strip()} ({current_parcel}/{total_parcels})",
                            'category': None,
                            'type': 'parcela'
                        })

                        # Criar parcelas futuras
                        if current_parcel < total_parcels:
                            base_date = datetime.strptime(d, '%Y-%m-%d').date()
                            for parcel_num in range(current_parcel + 1, total_parcels + 1):
                                due_date = add_months(base_date, parcel_num - current_parcel)
                                desc_parcela = f"{desc.strip()} ({parcel_num}/{total_parcels})"

                                future_installments.append({
                                    'due_date': due_date.isoformat(),
                                    'description': desc_parcela,
                                    'amount': parcel_amount,
                                    'current_installment': parcel_num,
                                    'total_installments': total_parcels
                                })

    # Inserir transações no banco de dados
    for tx in transactions_to_insert:
        cat_id = None
        if tx['category']:
            cat_id = importer_tools.category_name_id_map.get(tx['category'])
        else:
            cat_id = importer_tools.guess_category_id(tx['description'], conn)

        conn.execute("""
            INSERT INTO transactions (account_id, posted_date, amount, description, raw_type, imported_from, category_id, Usuario)
            VALUES (?,?,?,?,?,?,?,?)
        """, (account_id, tx['date'], tx['amount'], tx['description'], "FATURA_PDF",
              os.path.basename(path), cat_id, usuario))
        inserted += 1

    # Inserir parcelas futuras
    for installment in future_installments:
        cat_id = importer_tools.guess_category_id(installment['description'], conn)
        conn.execute("""
            INSERT INTO installments (account_id, description, category_id, due_date, amount, current_installment, total_installments, is_paid, Usuario)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (account_id, installment['description'], cat_id, installment['due_date'],
              installment['amount'], installment['current_installment'],
              installment['total_installments'], 0, usuario))

    # Processar pagamentos (valores POSITIVOS)
    for payment in payment_amounts:
        cat_pagamento_id = importer_tools.category_name_id_map.get('pagamento de fatura')
        conn.execute("""
            INSERT INTO transactions (account_id, posted_date, amount, description, raw_type, imported_from, category_id, Usuario)
            VALUES (?,?,?,?,?,?,?,?)
        """, (account_id, payment['date'], payment['amount'],
              payment['description'], "FATURA_PDF",
              os.path.basename(path), cat_pagamento_id, usuario))
        inserted += 1

    conn.commit()

    # Calcular total importado CORRETAMENTE (somente despesas, excluindo pagamentos)
    total_despesas = 0
    total_pagamentos = 0

    result_despesas = conn.execute("""
        SELECT SUM(amount) as total 
        FROM transactions 
        WHERE imported_from = ? AND account_id = ? AND Usuario = ? AND amount < 0
        AND description NOT LIKE 'DEBITO FATURA ANTERIOR%'
    """, (os.path.basename(path), account_id, usuario)).fetchone()

    result_pagamentos = conn.execute("""
        SELECT SUM(amount) as total 
        FROM transactions 
        WHERE imported_from = ? AND account_id = ? AND Usuario = ? AND amount > 0
        AND description LIKE 'PGTO FATURA%'
    """, (os.path.basename(path), account_id, usuario)).fetchone()

    if result_despesas and result_despesas['total']:
        total_despesas = abs(result_despesas['total'])

    if result_pagamentos and result_pagamentos['total']:
        total_pagamentos = result_pagamentos['total']

    conn.close()

    print(f"DEBUG: Transações encontradas: {len(transactions_to_insert)}")
    print(f"DEBUG: Pagamentos encontrados: {len(payment_amounts)}")
    print(f"DEBUG: Parcelas futuras: {len(future_installments)}")
    print(f"DEBUG: Total despesas: R$ {total_despesas:,.2f}")
    print(f"DEBUG: Total pagamentos: R$ {total_pagamentos:,.2f}")

    status_msg = f"OK - Despesas: R$ {total_despesas:,.2f} | Pagamentos: R$ {total_pagamentos:,.2f}" if inserted > 0 else "Nenhum lançamento lido"
    return (inserted, skipped, status_msg)


def import_bb_txt(path, account_id, account_type, should_invert, usuario=None):
    """
    Importador V6 (Competência Ajustada):
    - Ajusta datas de parcelas para a COMPETÊNCIA (mês anterior ao vencimento)
    - Mantém validação e correção de datas antigas
    """
    conn = get_conn()
    importer_tools.get_category_map(conn)

    inserted = 0
    skipped = 0
    ids_created = {'transactions': [], 'installments': []}

    try:
        with open(path, 'r', encoding='utf-8') as f:
            txt_all = f.read()
    except:
        try:
            with open(path, 'r', encoding='latin-1') as f:
                txt_all = f.read()
        except Exception as e:
            return (0, 0, f"Erro arquivo: {e}")

    # 1. Detectar Vencimento e Definir DATA DE COMPETÊNCIA
    fatura_date_obj = date.today()
    venc_match = re.search(r'Vencimento\s*:\s*(\d{2})\.(\d{2})\.(\d{4})', txt_all)
    if venc_match:
        d, m, y = map(int, venc_match.groups())
        fatura_date_obj = date(y, m, d)

    # LÓGICA DE COMPETÊNCIA:
    # Se a fatura vence no início do mês (ex: dia 10/11), ela refere-se aos gastos de Outubro.
    # Então, lançamos as parcelas no último dia do mês anterior (31/10) para cair no orçamento correto.
    if fatura_date_obj.day < 20:
        # Pega o primeiro dia do mês do vencimento e subtrai 1 dia = Último dia do mês anterior
        competency_date_obj = fatura_date_obj.replace(day=1) - timedelta(days=1)
    else:
        # Se vence no final do mês (ex: dia 25 ou 30), a competência é o próprio mês
        competency_date_obj = fatura_date_obj

    # Data que será usada para registrar as parcelas no banco
    invoice_post_date = competency_date_obj.isoformat()

    # 2. Ler Resumo para Validação
    resumo_compras_txt = 0.0
    resumo_pagamentos_txt = 0.0
    resumo_match = re.search(r'RESUMO EM REAL.*?([\d.,]+)\s+-\s+([\d.,-]+)\s+\+\s+([\d.,]+)\s+=\s+([\d.,]+)', txt_all,
                             re.DOTALL)
    if resumo_match:
        try:
            resumo_pagamentos_txt = abs(norm_decimal_br_to_float(resumo_match.group(2)))
            resumo_compras_txt = abs(norm_decimal_br_to_float(resumo_match.group(3)))
        except:
            pass

    lines = txt_all.split('\n')
    in_demonstrativo = False
    current_category_name = "Outros"

    section_map = {
        "Restaurantes": "Alimentação", "Transporte": "Transporte", "Saúde": "Saúde",
        "Educação": "Educação", "Serviços": "Serviços", "Vestuário": "Vestuário",
        "Supermercados": "Alimentação", "Viagens": "Lazer",
        "Outros lançamentos": "Outros", "Compras parceladas": "Parcelados"
    }

    transactions_batch = []
    installments_batch = []

    for line in lines:
        line = line.strip()
        if not line: continue

        if "DEMONSTRATIVO" in line: in_demonstrativo = True; continue
        if "RESUMO EM REAL" in line: in_demonstrativo = False; continue
        if not in_demonstrativo: continue

        if line in section_map:
            current_category_name = section_map[line]
            continue

        if "Data" in line and "Transações" in line: continue
        if "-----" in line or "SALDO FATURA" in line or "SubTotal" in line or "Total" in line: continue

        # --- CASO 1: PAGAMENTOS ---
        if "PGTO DEBITO CONTA" in line:
            match = re.search(r'(\d{2}\.\d{2}\.\d{4}).*?(-\s?[\d.,]+)\s+0,00$', line)
            if match:
                dt_str, val_str = match.groups()
                # Pagamento mantém a data real que saiu da conta
                tx_date = parse_date_any(dt_str.replace('.', '/'))
                amount_raw = abs(norm_decimal_br_to_float(val_str))

                transactions_batch.append({
                    'date': tx_date, 'desc': "PAGAMENTO DE FATURA", 'amount': amount_raw,
                    'cat_id': importer_tools.category_name_id_map.get('pagamento de fatura'), 'type': 'payment'
                })
                transactions_batch.append({
                    'date': tx_date, 'desc': "DEBITO FATURA ANTERIOR", 'amount': -amount_raw,
                    'cat_id': importer_tools.category_name_id_map.get('pagamento de fatura'), 'type': 'payment'
                })
            continue

        # --- CASO 2: COMPRAS PARCELADAS ---
        if "PARC" in line and "/" in line:
            pattern = r'(\d{2}\.\d{2}\.\d{4})(.+?)PARC\s+(\d{1,2})/(\d{1,2}).*?(\d{1,3}(?:\.\d{3})*,\d{2})\s+0,00'
            match = re.search(pattern, line)
            if match:
                dt_compra_str, desc_raw, parc_atual, parc_total, val_str = match.groups()

                purchase_date = parse_date_any(dt_compra_str.replace('.', '/'))
                description = desc_raw.strip()
                amount = -abs(norm_decimal_br_to_float(val_str))
                cur_p, tot_p = int(parc_atual), int(parc_total)

                # AQUI ESTÁ A MUDANÇA: Usamos invoice_post_date (Data da Competência)
                transactions_batch.append({
                    'date': invoice_post_date,
                    'desc': f"{description} ({cur_p}/{tot_p})",
                    'amount': amount,
                    'cat_id': importer_tools.guess_category_id(description, conn),
                    'type': 'parcela',
                    'orig_date': purchase_date
                })

                # Gerar parcelas FUTURAS (Baseadas no vencimento real para fluxo de caixa)
                if cur_p < tot_p:
                    # Para fluxo de caixa futuro, usamos a data de vencimento real da fatura como base
                    base_date_dt = fatura_date_obj
                    for i in range(1, (tot_p - cur_p) + 1):
                        next_p = cur_p + i
                        next_due = add_months(base_date_dt, i)
                        installments_batch.append({
                            'desc': f"{description} ({next_p}/{tot_p})",
                            'due': next_due.isoformat(),
                            'amt': amount,
                            'cur': next_p,
                            'tot': tot_p,
                            'p_date': purchase_date
                        })
            continue

        # --- CASO 3: COMPRAS À VISTA / OUTROS ---
        # Captura padrão com país
        match = re.search(r'(\d{2}\.\d{2}\.\d{4})(.+?)\s+(?:BR|US)\s+(\d{1,3}(?:\.\d{3})*,\d{2})\s+0,00', line)
        # Se não achar, tenta padrão sem país (Encargos)
        if not match:
            match = re.search(r'(\d{2}\.\d{2}\.\d{4})(.+?)\s+(\d{1,3}(?:\.\d{3})*,\d{2})\s+0,00', line)

        if match:
            # Ajuste de grupos dependendo da regex que pegou
            if len(match.groups()) == 3:  # Sem país
                d_str, desc_raw, val_str = match.groups()
            else:  # Com país (ignora o grupo do país)
                d_str, desc_raw, val_str = match.group(1), match.group(2), match.group(3)

            tx_date_real = parse_date_any(d_str.replace('.', '/'))

            # LÓGICA DE COMPETÊNCIA PARA COMPRAS À VISTA:
            # Se a compra à vista foi feita, por exemplo, dia 02/11, mas a fatura fecha dia 31/10,
            # essa compra só entraria na próxima. Se ela está NESTE arquivo, é porque ela pertence a esta fatura.
            # Mantemos a data real da compra para histórico, pois ela naturalmente cai dentro do período da fatura.
            # MAS, se a data for muito antiga (ajuste tardio), talvez devêssemos forçar a competência.
            # Por padrão, mantemos a data real para compras à vista, pois reflete o dia do gasto.

            description = desc_raw.strip()
            amount = -abs(norm_decimal_br_to_float(val_str))

            cat_id = None
            if current_category_name and current_category_name != "Outros":
                cat_id = importer_tools.category_name_id_map.get(current_category_name.lower())
            if not cat_id: cat_id = importer_tools.guess_category_id(description, conn)

            transactions_batch.append({
                'date': tx_date_real, 'desc': description, 'amount': amount,
                'cat_id': cat_id, 'type': 'despesa'
            })
            continue

    # --- INSERÇÃO ---
    total_imported_expense = 0.0
    total_imported_payment = 0.0

    cur = conn.cursor()
    for tx in transactions_batch:
        exists = cur.execute(
            "SELECT id FROM transactions WHERE account_id=? AND posted_date=? AND amount=? AND description=?",
            (account_id, tx['date'], tx['amount'], tx['desc'])).fetchone()
        if not exists:
            cur.execute("""
                INSERT INTO transactions (account_id, posted_date, amount, description, raw_type, imported_from, category_id, Usuario)
                VALUES (?,?,?,?,?,?,?,?)
            """, (account_id, tx['date'], tx['amount'], tx['desc'], "BB_TXT_SMART", os.path.basename(path),
                  tx['cat_id'], usuario))
            inserted += 1
            ids_created['transactions'].append(cur.lastrowid)

            if tx['amount'] < 0 and tx['desc'] != "DEBITO FATURA ANTERIOR":
                total_imported_expense += abs(tx['amount'])
            if tx['desc'] == "PAGAMENTO DE FATURA":
                total_imported_payment += tx['amount']
        else:
            skipped += 1

    for inst in installments_batch:
        cat_id = importer_tools.guess_category_id(inst['desc'], conn)
        cur.execute("""
            INSERT INTO installments (account_id, description, category_id, due_date, amount, current_installment, total_installments, is_paid, purchase_date, Usuario)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (account_id, inst['desc'], cat_id, inst['due'], inst['amt'], inst['cur'], inst['tot'], 0, inst['p_date'],
              usuario))
        ids_created['installments'].append(cur.lastrowid)

    conn.commit()
    conn.close()

    try:
        log_path = os.path.join(tempfile.gettempdir(), "last_import_planner.json")
        with open(log_path, 'w') as f:
            json.dump(ids_created, f)
    except:
        pass

    diff_expense = abs(resumo_compras_txt - total_imported_expense)
    diff_payment = abs(resumo_pagamentos_txt - total_imported_payment)

    status_msg = f"Processado: {inserted} inseridos, {skipped} ignorados.\nCompetência usada p/ parcelas: {competency_date_obj.strftime('%d/%m/%Y')}\n\n--- VALIDAÇÃO ---\n"

    if diff_expense < 1.0:
        status_msg += f"✅ COMPRAS: OK (TXT: {format_brl(resumo_compras_txt)} | Import: {format_brl(total_imported_expense)})\n"
    else:
        status_msg += f"⚠️ COMPRAS: DIVERGENTE (TXT: {format_brl(resumo_compras_txt)} | Import: {format_brl(total_imported_expense)})\n"

    if diff_payment < 1.0:
        status_msg += f"✅ PAGAMENTOS: OK"
    else:
        status_msg += f"⚠️ PAGAMENTOS: DIVERGENTE (Dif: {format_brl(diff_payment)})"

    return (inserted, skipped, status_msg)


#=======FinancialMath==========
class FinancialMath:
    @staticmethod
    def calculate_pmt_price(principal, rate_monthly, months):
        """Calcula parcela Tabela PRICE"""
        if rate_monthly == 0: return principal / months
        rate = rate_monthly / 100.0
        return principal * (rate * (1 + rate) ** months) / ((1 + rate) ** months - 1)

    @staticmethod
    def calculate_present_value_of_future_payment(installment_value, rate_monthly, months_anticipation):
        """
        Calcula o valor presente de uma parcela futura.
        VP = VF / (1 + i)^n
        """
        if months_anticipation <= 0: return installment_value
        rate = rate_monthly / 100.0
        return installment_value / ((1 + rate) ** months_anticipation)

    @staticmethod
    def calculate_sac_simulation(principal, rate_monthly, months):
        """Gera simulação SAC (Parcelas decrescentes)"""
        rate = rate_monthly / 100.0
        amortization = principal / months
        schedule = []
        balance = principal
        for i in range(1, months + 1):
            interest = balance * rate
            payment = amortization + interest
            balance -= amortization
            schedule.append({'n': i, 'payment': payment, 'interest': interest, 'amort': amortization, 'balance': max(0, balance)})
        return schedule

    @staticmethod
    def calculate_price_simulation(principal, rate_monthly, months):
        """Gera simulação PRICE (Parcelas fixas)"""
        pmt = FinancialMath.calculate_pmt_price(principal, rate_monthly, months)
        rate = rate_monthly / 100.0
        schedule = []
        balance = principal
        for i in range(1, months + 1):
            interest = balance * rate
            amortization = pmt - interest
            balance -= amortization
            schedule.append({'n': i, 'payment': pmt, 'interest': interest, 'amort': amortization, 'balance': max(0, balance)})
        return schedule

    @staticmethod
    def calculate_prepayment_discount(installment_value, rate_monthly, months_anticipated):
        """Calcula valor presente de parcelas antecipadas (Desconto)"""
        rate = rate_monthly / 100.0
        # Valor Presente = Parcela / (1 + i)^n
        present_value = installment_value / ((1 + rate) ** months_anticipated)
        discount = installment_value - present_value
        return present_value, discount

# ===== Relatórios (Queries) =====
def get_accounts_with_balance(conn=None, usuario=None):
    """V18.2: CORRIGIDO. Inclui novos campos de investimento e cheque especial."""
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True

    query = """
        SELECT a.id, a.name, a.type, a.institution, a.card_limit,
               a.invoice_close_day, a.invoice_due_day,
               a.overdraft_limit, a.overdraft_rate,
               a.investment_rate_annual, a.investment_rate_monthly,
               a.linked_account_id,
               CASE
                   WHEN a.type = 'cartão_credito' THEN ROUND(COALESCE(SUM(t.amount), 0), 2)
                   ELSE ROUND(COALESCE(SUM(t.amount), 0) + a.opening_balance, 2)
               END AS Saldo
        FROM accounts a
        LEFT JOIN transactions t ON t.account_id = a.id
        WHERE a.Usuario = ?
        GROUP BY a.id, a.name, a.type, a.institution, a.card_limit,
                 a.invoice_close_day, a.invoice_due_day, a.overdraft_limit,
                 a.overdraft_rate, a.investment_rate_annual, a.investment_rate_monthly,
                 a.linked_account_id
        ORDER BY 
            CASE 
                WHEN a.type = 'corrente' THEN 1
                WHEN a.type = 'investimento_automatico' THEN 2
                WHEN a.type = 'investimento' THEN 3
                WHEN a.type = 'poupança' THEN 4
                WHEN a.type = 'cartão_credito' THEN 5
                ELSE 6
            END,
            a.name
    """
    result = conn.execute(query, (usuario,)).fetchall()
    if close_conn:
        conn.close()
    return result


def get_accounts_with_balance_cached(conn=None, usuario=None):
    """Versão em cache para melhor performance"""
    cache_key = f"accounts_with_balance_{usuario}"
    cached = cache_manager.get(cache_key)
    if cached is not None:
        return cached

    result = get_accounts_with_balance(conn, usuario)
    cache_manager.set(cache_key, result, 60)  # Cache por 1 minuto
    return result


def get_account_details(acc_id, conn=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    result = conn.execute("SELECT * FROM accounts WHERE id = ?", (acc_id,)).fetchone()
    if close_conn: conn.close()
    return result


def get_cashflow_monthly(conn=None, usuario=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    query = """
        SELECT substr(posted_date,1,7) AS Competência,
               ROUND(SUM(CASE WHEN amount>0 THEN amount ELSE 0 END),2) AS Entradas,
               ROUND(SUM(CASE WHEN amount<0 THEN -amount ELSE 0 END),2) AS Saídas,
               ROUND(SUM(amount),2) AS Líquido
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        WHERE a.type IN ('corrente', 'poupança', 'outro')
        AND a.Usuario = ?
        GROUP BY substr(posted_date,1,7)
        ORDER BY Competência DESC
        LIMIT 12
    """
    result = conn.execute(query, (usuario,)).fetchall()
    if close_conn: conn.close()
    return result


def get_transactions(limit=50, offset=0, conn=None, usuario=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    query = f"""
        SELECT t.id, t.posted_date, t.description, t.amount, a.name AS account_name, c.name AS category_name
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        LEFT JOIN categories c ON c.id = t.category_id
        WHERE a.Usuario = ?
        ORDER BY t.posted_date DESC, t.id DESC
        LIMIT {int(limit)} OFFSET {int(offset)}
    """
    result = conn.execute(query, (usuario,)).fetchall()
    if close_conn: conn.close()
    return result


def get_transactions_filtered(limit=50, offset=0, desc_filter="", category_filter="", type_filter="Todos",
                              account_filter="Todas", conn=None, usuario=None):
    """Query modificada para suportar filtros avançados"""
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True

    query = """
        SELECT t.id, t.posted_date, t.description, t.amount, a.name AS account_name, c.name AS category_name
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        LEFT JOIN categories c ON c.id = t.category_id
        WHERE a.Usuario = ?
    """
    params = [usuario]

    # Filtro por descrição
    if desc_filter:
        query += " AND t.description LIKE ?"
        params.append(f"%{desc_filter}%")

    # Filtro por categoria
    if category_filter and category_filter != "Todas":
        query += " AND c.name = ?"
        params.append(category_filter)

    # Filtro por tipo (Entrada/Saída)
    if type_filter == "Entrada":
        query += " AND t.amount > 0"
    elif type_filter == "Saída":
        query += " AND t.amount < 0"

    # Filtro por conta
    if account_filter and account_filter != "Todas":
        query += " AND a.name = ?"
        params.append(account_filter)

    query += f" ORDER BY t.posted_date DESC, t.id DESC LIMIT {int(limit)} OFFSET {int(offset)}"

    result = conn.execute(query, params).fetchall()
    if close_conn: conn.close()
    return result


def get_transactions_by_date_range(conn, account_id, start_date, end_date, usuario=None):
    """V15: Nova query para o modal de detalhes da fatura."""
    query = """
        SELECT id, posted_date, description, amount
        FROM transactions
        WHERE account_id = ? AND posted_date BETWEEN ? AND ? AND Usuario = ?
        ORDER BY posted_date DESC, id DESC
    """
    return conn.execute(query, (account_id, start_date.isoformat(), end_date.isoformat(), usuario)).fetchall()


def get_transactions_by_category_and_date(conn, category_name, start_date, end_date, usuario=None):
    """V18: Query para detalhes do gráfico por categoria."""
    query = """
        SELECT t.posted_date, t.description, t.amount, a.name AS account_name
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        JOIN categories c ON c.id = t.category_id
        WHERE c.name = ? 
          AND t.amount < 0 
          AND t.posted_date BETWEEN ? AND ?
          AND a.Usuario = ?
        ORDER BY t.posted_date DESC
    """
    return conn.execute(query, (category_name, start_date.isoformat(), end_date.isoformat(), usuario)).fetchall()


def get_transaction_details(tx_id, conn=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    result = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    if close_conn: conn.close()
    return result


def get_all_accounts_kv(conn=None, usuario=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    result = {r['name']: r['id'] for r in
              conn.execute("SELECT id, name FROM accounts WHERE Usuario = ? ORDER BY name", (usuario,))}
    if close_conn: conn.close()
    return result


def get_all_categories_kv(conn=None, kind='all', usuario=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    query = "SELECT id, name FROM categories WHERE Usuario = ?"
    params = [usuario]
    if kind != 'all':
        query += " AND kind = ?"
        params.append(kind)
    query += " ORDER BY name"
    result = {r['name']: r['id'] for r in conn.execute(query, params)}
    if close_conn: conn.close()
    return result


def get_expenses_by_category(conn, start_date: str, end_date: str, usuario=None):
    query = """
        SELECT 
            COALESCE(c.name, 'Desconhecido') as category_name,
            SUM(-t.amount) as total
        FROM transactions t
        LEFT JOIN categories c ON t.category_id = c.id
        JOIN accounts a ON t.account_id = a.id
        WHERE 
            t.amount < 0 
            AND a.type IN ('corrente', 'poupança', 'outro', 'cartão_credito')
            AND c.kind = 'expense'
            AND t.posted_date BETWEEN ? AND ?
            AND a.Usuario = ?
        GROUP BY category_name
        HAVING total > 0
        ORDER BY total DESC
    """
    return conn.execute(query, (start_date, end_date, usuario)).fetchall()


def get_budgets_summary(conn, month_year: str, usuario=None):
    query = """
        SELECT
            b.id,
            b.month_year,
            c.name as category_name,
            b.amount as orcado,
            COALESCE(SUM(-t.amount), 0) as gasto
        FROM budgets b
        JOIN categories c ON c.id = b.category_id
        LEFT JOIN transactions t ON 
            t.category_id = b.category_id 
            AND substr(t.posted_date, 1, 7) = b.month_year
            AND t.amount < 0
            AND t.Usuario = ?
        WHERE b.month_year = ? AND b.Usuario = ?
        GROUP BY b.id, b.month_year, c.name, b.amount
        ORDER BY b.month_year DESC, c.name
    """
    return conn.execute(query, (usuario, month_year, usuario)).fetchall()


# ===== V16: Lógica de Parcelas =====
def get_pending_installments_summary(conn, account_id, start_date, usuario=None):
    """Soma todas as parcelas futuras (pendentes) a partir de uma data."""
    query = """
        SELECT COALESCE(SUM(amount), 0) as total_due
        FROM installments
        WHERE account_id = ? AND is_paid = 0 AND due_date >= ? AND Usuario = ?
    """
    r = conn.execute(query, (account_id, start_date.isoformat(), usuario)).fetchone()
    # Retorna um valor negativo (ex: -4000.00)
    return r['total_due'] if r else 0.0


def get_installments_for_period(conn, account_id, start_date, end_date, usuario=None):
    """Soma as parcelas que vencem em um período específico."""
    query = """
        SELECT COALESCE(SUM(amount), 0) as total_period
        FROM installments
        WHERE account_id = ? AND is_paid = 0 AND due_date BETWEEN ? AND ? AND Usuario = ?
    """
    r = conn.execute(query, (account_id, start_date.isoformat(), end_date.isoformat(), usuario)).fetchone()
    # Retorna um valor negativo (ex: -150.00)
    return r['total_period'] if r else 0.0


def get_installments_details_for_period(conn, account_id, start_date, end_date, usuario=None):
    """V16: Pega os detalhes das parcelas para o modal."""
    query = """
        SELECT due_date, description, amount
        FROM installments
        WHERE account_id = ? AND is_paid = 0 AND due_date BETWEEN ? AND ? AND Usuario = ?
        ORDER BY due_date
    """
    return conn.execute(query, (account_id, start_date.isoformat(), end_date.isoformat(), usuario)).fetchall()


# ===== Novas Funções para Recorrentes =====
def get_recurring_transactions(conn=None, usuario=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True
    result = conn.execute("""
        SELECT rt.*, c.name as category_name, a.name as account_name
        FROM recurring_transactions rt
        LEFT JOIN categories c ON c.id = rt.category_id
        LEFT JOIN accounts a ON a.id = rt.account_id
        WHERE rt.Usuario = ? AND rt.is_active = 1
        ORDER BY rt.next_due_date
    """, (usuario,)).fetchall()
    if close_conn: conn.close()
    return result


def get_due_bills(conn=None, usuario=None):
    """Obtém contas a vencer (parcelas e recorrentes)"""
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True

    # Parcelas futuras
    installments = conn.execute("""
        SELECT i.*, a.name as account_name 
        FROM installments i 
        JOIN accounts a ON i.account_id = a.id 
        WHERE i.is_paid = 0 AND i.due_date >= ? AND i.Usuario = ?
        ORDER BY i.due_date
    """, (date.today().isoformat(), usuario)).fetchall()

    # Recorrentes próximos
    recurring = conn.execute("""
        SELECT rt.*, a.name as account_name
        FROM recurring_transactions rt
        LEFT JOIN accounts a ON a.id = rt.account_id
        WHERE rt.is_active = 1 AND rt.next_due_date BETWEEN ? AND ? AND rt.Usuario = ?
        ORDER BY rt.next_due_date
    """, (date.today().isoformat(), (date.today() + timedelta(days=30)).isoformat(), usuario)).fetchall()

    if close_conn: conn.close()
    return installments, recurring


# ===== Lógica de Cartões de Crédito (V16 - Com Parcelas) =====
def get_invoice_dates(card_account: sqlite3.Row, target_date: date = None):
    if target_date is None:
        target_date = date.today()

    close_day = card_account['invoice_close_day']
    due_day = card_account['invoice_due_day']

    # Se não tem dias configurados, é cartão com data variável
    if not close_day or not due_day:
        return None

    # Lógica para cartões com dia fixo (mantida igual)
    if target_date.day <= close_day:
        current_invoice_end_date = target_date.replace(day=close_day)
    else:
        next_month = target_date + timedelta(days=30)
        current_invoice_end_date = next_month.replace(day=close_day)

    prev_month = current_invoice_end_date - timedelta(days=28)
    current_invoice_start_date = (prev_month.replace(day=close_day) + timedelta(days=1))

    if due_day < close_day:
        current_invoice_due_date = (current_invoice_end_date + timedelta(days=15)).replace(day=due_day)
    else:
        current_invoice_due_date = current_invoice_end_date.replace(day=due_day)

    future_invoice_start_date = current_invoice_end_date + timedelta(days=1)
    future_month = future_invoice_start_date + timedelta(days=30)
    future_invoice_end_date = future_month.replace(day=close_day)

    return {
        "current_start": current_invoice_start_date,
        "current_end": current_invoice_end_date,
        "current_due": current_invoice_due_date,
        "future_start": future_invoice_start_date,
        "future_end": future_invoice_end_date,
    }


def get_invoice_summary(account_id: int, start_date: date, end_date: date, conn=None, usuario=None):
    close_conn = False
    if conn is None:
        conn = get_conn()
        close_conn = True

    query_tx = """
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM transactions
        WHERE account_id = ? AND posted_date BETWEEN ? AND ? AND Usuario = ?
    """
    r_tx = conn.execute(query_tx, (account_id, start_date.isoformat(), end_date.isoformat(), usuario)).fetchone()
    total_tx = r_tx['total'] if r_tx else 0.0

    total_installments = get_installments_for_period(conn, account_id, start_date, end_date, usuario)

    if close_conn: conn.close()

    return -(total_tx + total_installments)


# ===== UI =====
class ProApp(ctk.CTk):
    def __init__(self, username=None):
        super().__init__()
        self.username = username or "default"
        self.init_user_defaults()
        os.makedirs(DB_DIR, exist_ok=True)

        # CONFIGURAÇÃO IMEDIATA DE TELA CHEIA
        self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")
        self.minsize(1400, 768)


        self.chat_search_enabled = False  # Padrão: Economia de tokens (OFF)

        # Inicializar IA
        self.gemini_ai = GeminiAI()

        # Variáveis de controle
        self.editor_window = None
        self.account_editor_window = None
        self.importer_tools = ImporterTools()
        self.transaction_page = 0
        self.current_transaction_date_header = None

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title(f"{APP_NAME} v{APP_VERSION} - {self.username}")
        # Restaurar bordas após um breve delay
        self.after(100, self.restore_window)

    def restore_window(self):
        """Restaura as bordas da janela mas mantém maximizado"""
        self.overrideredirect(False)
        self.state('zoomed')

        self.geometry("1400x768")  # Aumentado para acomodar sidebar maior
        self.minsize(1280, 720)

        self.nav_icons = self.load_icons()

        # Layout principal com scrollbar na sidebar
        self.main_container = ctk.CTkFrame(self, corner_radius=0)
        self.main_container.pack(fill="both", expand=True)

        # Sidebar aumentada
        self.sidebar_frame = ctk.CTkFrame(self.main_container, width=280, corner_radius=0)  # Aumentado de 250 para 280
        self.sidebar_frame.pack(side="left", fill="y")
        self.sidebar_frame.pack_propagate(False)  # Impede que a sidebar encolha

        # Canvas com scrollbar para a sidebar
        self.sidebar_canvas = ctk.CTkScrollableFrame(self.sidebar_frame, corner_radius=0)
        self.sidebar_canvas.pack(fill="both", expand=True, padx=0, pady=0)

        self.main = ctk.CTkFrame(self.main_container, corner_radius=0, fg_color="#2b2b2b")
        self.main.pack(side="left", fill="both", expand=True)

        # Logo e informações
        self.logo = ctk.CTkLabel(self.sidebar_canvas, text="MF FINANCIER",
                                 font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=20, weight="bold"))
        self.logo.pack(padx=20, pady=(20, 10), anchor="w")

        # Carregar logo MF
        try:
            logo_path = os.path.join(ICONS_DIR, "MF.png")
            if os.path.exists(logo_path):
                logo_img = Image.open(logo_path)
                logo_img = logo_img.resize((40, 40), Image.Resampling.LANCZOS)
                self.logo_image = ctk.CTkImage(logo_img, size=(40, 40))
                logo_label = ctk.CTkLabel(self.sidebar_canvas, image=self.logo_image, text="")
                logo_label.pack(padx=20, pady=(0, 10))
        except Exception as e:
            print(f"Erro ao carregar logo: {e}")

        self.db_label = ctk.CTkLabel(self.sidebar_canvas, text=f"Usuário: {self.username}",
                                     wraplength=240,  # Aumentado para sidebar maior
                                     font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=11))
        self.db_label.pack(padx=20, pady=(0, 20), anchor="w")

        # Botões de navegação atualizados
        self.nav_buttons = {
            "Dashboard": ctk.CTkButton(self.sidebar_canvas, text="Dashboard",
                                       image=self.nav_icons.get("Dashboard"),
                                       compound="left", anchor="w",
                                       font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                       command=lambda: self.select_tab("Dashboard")),

            "Calendário": ctk.CTkButton(self.sidebar_canvas, text="Calendário",
                                        # Tenta pegar o ícone específico, se não tiver usa dashboard como fallback
                                        image=self.nav_icons.get("Calendário", self.nav_icons.get("Dashboard")),
                                        compound="left", anchor="w",
                                        font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                        command=lambda: self.select_tab("Calendário")),

            "Contas a Vencer": ctk.CTkButton(self.sidebar_canvas, text="Contas a Vencer",
                                             image=self.nav_icons.get("Contas a Vencer"),
                                             compound="left", anchor="w",
                                             font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                             command=lambda: self.select_tab("Contas a Vencer")),


            "Transações": ctk.CTkButton(self.sidebar_canvas, text="Transações",
                                        image=self.nav_icons.get("Transações"),
                                        compound="left", anchor="w",
                                        font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                        command=lambda: self.select_tab("Transações")),

            "Cartões de Crédito": ctk.CTkButton(self.sidebar_canvas, text="Cartões de Crédito",
                                                image=self.nav_icons.get("Cartões de Crédito"),
                                                compound="left", anchor="w",
                                                font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                                command=lambda: self.select_tab("Cartões de Crédito")),


            "Recorrentes": ctk.CTkButton(self.sidebar_canvas, text="Recorrentes",
                                         image=self.nav_icons.get("Recorrentes"),
                                         compound="left", anchor="w",
                                         font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                         command=lambda: self.select_tab("Recorrentes")),

            "Orçamentos": ctk.CTkButton(self.sidebar_canvas, text="Orçamentos",
                                        image=self.nav_icons.get("Orçamentos"),
                                        compound="left", anchor="w",
                                        font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                        command=lambda: self.select_tab("Orçamentos")),

            "Contas": ctk.CTkButton(self.sidebar_canvas, text="Contas",
                                    image=self.nav_icons.get("Contas"),
                                    compound="left", anchor="w",
                                    font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                    command=lambda: self.select_tab("Contas")),
            "Lista de Desejos": ctk.CTkButton(self.sidebar_canvas, text="Lista de Desejos",
                                              image=self.nav_icons.get("Lista de Desejos"),
                                              compound="left", anchor="w",
                                              font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                              command=lambda: self.select_tab("Lista de Desejos")),

            "Importar": ctk.CTkButton(self.sidebar_canvas, text="Importar",
                                      image=self.nav_icons.get("Importar"),
                                      compound="left", anchor="w",
                                      font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                      command=lambda: self.select_tab("Importar")),

            "Chat IA": ctk.CTkButton(self.sidebar_canvas, text="Chat IA",
                                     image=self.nav_icons.get("Chat IA"),
                                     compound="left", anchor="w",
                                     font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                     command=lambda: self.select_tab("Chat IA")),

            "Patrimônios": ctk.CTkButton(self.sidebar_canvas, text="Patrimônios",
                                         # Se não tiver ícone assets.png, usa dashboard como provisório
                                         image=self.nav_icons.get("Patrimônios", self.nav_icons.get("Patrimônios")),
                                         compound="left", anchor="w",
                                         font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                         command=lambda: self.select_tab("Patrimônios")),

            "Categorias/Tipos": ctk.CTkButton(self.sidebar_canvas, text="Categorias/Tipos",
                                              image=self.nav_icons.get("Categorias/Tipos"),
                                              compound="left", anchor="w",
                                              font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                              command=lambda: self.select_tab("Categorias/Tipos")),

            "Relatórios": ctk.CTkButton(self.sidebar_canvas, text="Relatórios",
                                        image=self.nav_icons.get("Relatórios"),
                                        compound="left", anchor="w",
                                        font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                        command=lambda: self.select_tab("Relatórios")),

            "Logs": ctk.CTkButton(self.sidebar_canvas, text="Logs",
                                  image=self.nav_icons.get("Logs"),
                                  compound="left", anchor="w",
                                  font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                  command=lambda: self.select_tab("Logs")),

            "Meu Perfil": ctk.CTkButton(self.sidebar_canvas, text="Meu Perfil",
                                        image=self.nav_icons.get("Meu Perfil"),
                                        compound="left", anchor="w",
                                        font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                        command=self.build_user_profile_window),

            "Configurações": ctk.CTkButton(self.sidebar_canvas, text="Configurações",
                                           image=self.nav_icons.get("Configurações"),
                                           compound="left", anchor="w",
                                           font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD),
                                           command=lambda: self.select_tab("Configurações")),
        }

        # Configuração visual dos botões
        btn_font = ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD)
        for name, btn in self.nav_buttons.items():
            btn.configure(font=btn_font, fg_color="transparent", hover_color="#333333",
                          height=42, border_spacing=12)
            btn.pack(padx=20, pady=4, fill="x")

        btn_font = ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=14)
        for name, btn in self.nav_buttons.items():
            btn.configure(font=btn_font, fg_color="transparent", hover_color="#333333", height=42,
                          border_spacing=12)  # Aumentado height e spacing
            btn.pack(padx=20, pady=4, fill="x")

        self.btn_theme = ctk.CTkOptionMenu(self.sidebar_canvas, values=["blue", "dark-blue", "green"],
                                           command=self.apply_theme)
        self.btn_theme.set("dark-blue")
        self.btn_theme.pack(padx=20, pady=20, fill="x", side="bottom")

        self.tabs = {}
        for name in self.nav_buttons.keys():
            if name != "Meu Perfil":  # Meu Perfil não é uma aba normal
                tab_frame = ctk.CTkFrame(self.main, corner_radius=0, fg_color="transparent")
                tab_frame.grid(row=0, column=0, sticky="nsew", padx=20, pady=10)
                self.tabs[name] = tab_frame

        self.main.grid_rowconfigure(0, weight=1)
        self.main.grid_columnconfigure(0, weight=1)

        # Build pages
        self.build_dashboard()
        self.build_transactions()
        self.build_accounts()
        self.build_credit_cards()
        self.build_due_bills()
        self.build_recurring()
        self.build_import()
        self.build_categories_manager()
        self.build_wishlist()
        self.build_budgets()
        self.build_reports()
        self.build_logs()
        self.build_chat_ai()
        self.build_config()

        self.select_tab("Dashboard")
        self.perform_auto_backup()
        self.refresh_all(is_initial_load=True)

    def init_user_defaults(self):
        """Verifica se o usuário é novo e cria dados padrão se necessário"""
        conn = get_conn()
        try:
            # 1. Verifica se já existem categorias para este usuário
            check = conn.execute("SELECT count(*) as cnt FROM categories WHERE Usuario = ?",
                                 (self.username,)).fetchone()

            if check['cnt'] == 0:
                print(f"Inicializando padrões para novo usuário: {self.username}")

                # --- CATEGORIAS PADRÃO ---
                default_cats = [
                    ('Salários', 'income'), ('Rendimentos', 'income'), ('Vendas', 'income'),
                    ('Moradia', 'expense'), ('Alimentação', 'expense'), ('Transporte', 'expense'),
                    ('Saúde', 'expense'), ('Educação', 'expense'), ('Lazer', 'expense'),
                    ('Vestuário', 'expense'), ('Tarifas Bancárias', 'expense'),
                    ('Impostos/Taxas', 'expense'), ('Assinaturas/Serviços', 'expense'),
                    ('Transferência', 'transfer'), ('Pagamento de Fatura', 'transfer'),
                    ('Ajuste de Saldo', 'unknown'), ('Desconhecido', 'unknown')
                ]

                for name, kind in default_cats:
                    conn.execute("INSERT INTO categories (name, kind, Usuario) VALUES (?, ?, ?)",
                                 (name, kind, self.username))

                # --- TIPOS DE DESPESA (PRIORIDADES) ---
                default_exp_types = [
                    ('Essencial', 1), ('Importante', 2), ('Flexível', 3),
                    ('Supérfluo', 4), ('Emergência', 1)
                ]
                for name, prio in default_exp_types:
                    conn.execute("INSERT INTO expense_types (name, priority, Usuario) VALUES (?, ?, ?)",
                                 (name, prio, self.username))

                # --- TIPOS DE RECEITA ---
                default_inc_types = ['Salário', 'Pró-Labore', 'Rendimentos', 'Freelance', 'Presente']
                for name in default_inc_types:
                    conn.execute("INSERT INTO income_types (name, Usuario) VALUES (?, ?)",
                                 (name, self.username))

                conn.commit()
                # Limpar cache para garantir que os novos dados apareçam
                cache_manager.clear()

        except Exception as e:
            print(f"Erro ao inicializar padrões: {e}")
        finally:
            conn.close()

    def revert_last_import(self):
        """Reverte a última importação baseada no log JSON"""
        try:
            log_path = os.path.join(tempfile.gettempdir(), "last_import_planner.json")
            if not os.path.exists(log_path):
                messagebox.showinfo("Aviso", "Nenhum registro de importação recente encontrado.")
                return

            if not messagebox.askyesno("Confirmar Reversão",
                                       "Deseja excluir TODOS os registros da última importação?\nIsso não pode ser desfeito."):
                return

            with open(log_path, 'r') as f:
                ids = json.load(f)

            conn = get_conn()
            tx_count = 0
            inst_count = 0

            if ids.get('transactions'):
                tx_ids = ','.join(map(str, ids['transactions']))
                conn.execute(f"DELETE FROM transactions WHERE id IN ({tx_ids})")
                tx_count = len(ids['transactions'])

            if ids.get('installments'):
                inst_ids = ','.join(map(str, ids['installments']))
                conn.execute(f"DELETE FROM installments WHERE id IN ({inst_ids})")
                inst_count = len(ids['installments'])

            conn.commit()
            conn.close()

            # Apagar o arquivo de log para evitar reversão dupla
            os.remove(log_path)

            messagebox.showinfo("Sucesso",
                                f"Reversão concluída.\nTransações removidas: {tx_count}\nParcelas removidas: {inst_count}")
            self.refresh_all()

        except Exception as e:
            messagebox.showerror("Erro", f"Falha na reversão: {e}")

    def open_mass_delete_tool(self):
        """Abre ferramenta de exclusão em massa"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus();
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("Exclusão em Massa")
        self.editor_window.geometry("400x350")
        self.editor_window.attributes("-topmost", True)

        conn = get_conn()
        accounts = get_all_accounts_kv(conn, self.username)
        conn.close()

        form = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        form.pack(padx=20, pady=20, fill="both", expand=True)

        ctk.CTkLabel(form, text="Excluir Transações", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(0, 15))

        ctk.CTkLabel(form, text="Conta:").pack(anchor="w")
        cmb_acc = ctk.CTkOptionMenu(form, values=["Todas"] + list(accounts.keys()))
        cmb_acc.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Data Início (DD/MM/AAAA):").pack(anchor="w")
        ed_start = ctk.CTkEntry(form)
        ed_start.bind("<KeyRelease>", lambda e: self.format_date_entry(ed_start))
        ed_start.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Data Fim (DD/MM/AAAA):").pack(anchor="w")
        ed_end = ctk.CTkEntry(form)
        ed_end.bind("<KeyRelease>", lambda e: self.format_date_entry(ed_end))
        ed_end.pack(fill="x", pady=(0, 20))

        def run_delete():
            acc_name = cmb_acc.get()
            start = parse_date_any(ed_start.get())
            end = parse_date_any(ed_end.get())

            if not start or not end:
                messagebox.showwarning("Erro", "Datas inválidas.", parent=self.editor_window)
                return

            query = "DELETE FROM transactions WHERE posted_date BETWEEN ? AND ? AND Usuario = ?"
            params = [start, end, self.username]

            desc_conta = "Todas as contas"
            if acc_name != "Todas":
                acc_id = accounts[acc_name]
                query += " AND account_id = ?"
                params.append(acc_id)
                desc_conta = f"Conta: {acc_name}"

            if messagebox.askyesno("PERIGO",
                                   f"Tem certeza que deseja excluir transações de\n{start} até {end}\n{desc_conta}?",
                                   parent=self.editor_window):
                conn = get_conn()
                cursor = conn.execute(query, params)
                deleted = cursor.rowcount
                conn.commit()
                conn.close()
                messagebox.showinfo("Sucesso", f"{deleted} transações excluídas.", parent=self.editor_window)
                self.refresh_all()
                self.editor_window.destroy()

        ctk.CTkButton(form, text="Excluir Definitivamente", fg_color=COLOR_EXPENSE, command=run_delete).pack(fill="x")


    def load_icons(self):
        icon_names = {
            "Dashboard": "dashboard.png", "Transações": "transactions.png",
            "Contas": "accounts.png", "Cartões de Crédito": "credit_card.png",
            "Contas a Vencer": "due_bills.png", "Recorrentes": "recurring.png",
            "Importar": "import.png", "Categorias/Tipos": "categories.png",
            "Lista de Desejos": "wishlist.png", "Orçamentos": "budget.png",
            "Relatórios": "reports.png", "Logs": "logs.png",
            "Chat IA": "chat.png", "Configurações": "settings.png",
            "Meu Perfil": "profile.png", "Calendário": "calendar.png", "Patrimônios": "patrimonio.png"

        }
        icons = {}
        for name, filename in icon_names.items():
            path = os.path.join(ICONS_DIR, filename)
            if os.path.exists(path):
                try:
                    img = Image.open(path)
                    icons[name] = ctk.CTkImage(img, size=(24, 24))
                except Exception as e:
                    print(f"Erro ao carregar ícone {filename}: {e}")
            else:
                print(f"Aviso: Ícone não encontrado em {path}")
        return icons

    def select_tab(self, name):
        active_color = ctk.ThemeManager.theme["CTkButton"]["fg_color"]
        for btn_name, btn in self.nav_buttons.items():
            if btn_name in self.tabs:  # Apenas para abas normais
                btn.configure(fg_color=active_color if btn_name == name else "transparent")

        if name in self.tabs:
            self.tabs[name].tkraise()

        # Refresh da aba selecionada
        if name == "Dashboard":
            self.refresh_dashboard()
        elif name == "Transações":
            self.refresh_transactions(clear_list=True)
        elif name == "Contas":
            self.refresh_accounts()
        elif name == "Cartões de Crédito":
            self.refresh_credit_cards()
        elif name == "Contas a Vencer":
            self.refresh_due_bills()
        elif name == "Recorrentes":
            self.refresh_recurring()
        elif name == "Orçamentos":
            self.load_budgets()
        elif name == "Categorias/Tipos":
            self.load_categories()
        elif name == "Lista de Desejos":
            self.load_wishlist()
        elif name == "Logs":
            self.refresh_logs()
        elif name == "Relatórios":
            self.refresh_reports()
        elif name == "Chat IA":
            pass  # Não precisa de refresh especial
        elif name == "Configurações":
            pass  # Não precisa de refresh especial
        elif name == "Calendário": self.build_calendar_view()

        elif name == "Patrimônios": self.build_assets()

    def refresh_all(self, is_initial_load=False):
        # Limpar cache antes de atualizar
        cache_manager.clear()

        self.importer_tools.category_name_id_map = None
        self.importer_tools.category_keyword_map = None

        self.refresh_dashboard()
        self.refresh_transactions(clear_list=True)
        self.refresh_accounts()
        self.refresh_credit_cards()
        self.refresh_due_bills()
        self.refresh_recurring()

        # REMOVA completamente esta linha:
        # self.load_types()  ← ESTÁ CAUSANDO O ERRO

        self.load_wishlist()
        self.load_budgets()
        self.refresh_logs()

        if not is_initial_load:
            self.manual_refresh_chart()

    def apply_theme(self, name):
        try:
            ctk.set_default_color_theme(name)
            active_tab_name = None
            for name, btn in self.nav_buttons.items():
                if btn.cget("fg_color") != "transparent":
                    active_tab_name = name
                    break
            if active_tab_name:
                self.select_tab(active_tab_name)
        except Exception as e:
            messagebox.showerror("Tema", f"Falha ao aplicar tema: {e}")

    #=================CALENDÁRIO==================
    def build_calendar_view(self):
        """Constrói a visualização de calendário (Com Parcelas + Faturas Estimadas + Recorrentes)"""
        tab = self.tabs["Calendário"]
        for w in tab.winfo_children(): w.destroy()

        # Configurações de Data
        today = date.today()
        if not hasattr(self, 'cal_current_date'):
            self.cal_current_date = today

        year = self.cal_current_date.year
        month = self.cal_current_date.month

        # --- HEADER ---
        header_frame = ctk.CTkFrame(tab, fg_color="transparent", height=50)
        header_frame.pack(fill="x", padx=20, pady=(15, 10))

        nav_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        nav_frame.pack(side="top")

        def change_month(delta):
            self.cal_current_date = add_months(self.cal_current_date, delta)
            self.build_calendar_view()

        ctk.CTkButton(nav_frame, text="◀", width=40, height=30, command=lambda: change_month(-1)).pack(side="left",
                                                                                                       padx=5)

        month_name = datetime(year, month, 1).strftime('%B %Y').upper()
        meses_pt = {1: 'JANEIRO', 2: 'FEVEREIRO', 3: 'MARÇO', 4: 'ABRIL', 5: 'MAIO', 6: 'JUNHO',
                    7: 'JULHO', 8: 'AGOSTO', 9: 'SETEMBRO', 10: 'OUTUBRO', 11: 'NOVEMBRO', 12: 'DEZEMBRO'}
        month_display = f"{meses_pt.get(month, month_name)} {year}"

        ctk.CTkLabel(nav_frame, text=month_display, font=ctk.CTkFont(size=24, weight="bold"), width=220).pack(
            side="left", padx=10)
        ctk.CTkButton(nav_frame, text="▶", width=40, height=30, command=lambda: change_month(1)).pack(side="left",
                                                                                                      padx=5)
        ctk.CTkButton(header_frame, text="Hoje", width=60, height=24, fg_color="transparent", border_width=1,
                      command=lambda: [setattr(self, 'cal_current_date', today), self.build_calendar_view()]).place(
            relx=1.0, rely=0.5, anchor="e")

        # --- COLETA DE DADOS INTELIGENTE ---
        start_date_month = date(year, month, 1)
        last_day = calendar.monthrange(year, month)[1]
        end_date_month = date(year, month, last_day)

        conn = get_conn()
        events_by_day = {}

        def add_event(day_int, desc, val, kind):
            if day_int not in events_by_day:
                events_by_day[day_int] = {'items': [], 'total': 0.0, 'has_income': False, 'has_expense': False}
            events_by_day[day_int]['items'].append({'desc': desc, 'val': val, 'type': kind})
            events_by_day[day_int]['total'] += val
            if val > 0: events_by_day[day_int]['has_income'] = True
            if val < 0: events_by_day[day_int]['has_expense'] = True

        # 1. PARCELAS (INSTALLMENTS) - Lógica corrigida
        # Busca parcelas que vencem neste mês E que não foram pagas
        inst = conn.execute("""
            SELECT due_date, description, amount 
            FROM installments 
            WHERE is_paid = 0 
            AND due_date BETWEEN ? AND ? 
            AND Usuario = ?
        """, (start_date_month.isoformat(), end_date_month.isoformat(), self.username)).fetchall()

        for i in inst:
            try:
                d = int(i['due_date'].split('-')[2])
                # Parcelas são sempre saída (negativo), garantindo o sinal
                val = -abs(i['amount'])
                add_event(d, f"{i['description']}", val, 'Parcela')
            except:
                pass

        # 2. FATURAS DE CARTÃO (PROJEÇÃO INTELIGENTE)
        # Isso responde sua dúvida: calcula o valor a pagar baseado nas compras importadas
        cards = conn.execute("SELECT * FROM accounts WHERE type='cartão_credito' AND Usuario=?",
                             (self.username,)).fetchall()

        for card in cards:
            # Verifica se o vencimento deste cartão cai neste mês visualizado
            if card['invoice_due_day']:
                due_day = card['invoice_due_day']

                # Só processa se o dia de vencimento existir neste mês (ex: dia 31 em fev)
                if due_day <= last_day:
                    # Calcula datas da fatura para este mês de visualização
                    # Data de vencimento visualizada
                    target_due_date = date(year, month, due_day)

                    # Recalcula o período de fechamento para chegar nesta data de vencimento
                    dates = get_invoice_dates(card, target_due_date)

                    if dates:
                        # Soma transações + parcelas que caem nessa fatura
                        total_fatura = get_invoice_summary(card['id'], dates['current_start'], dates['current_end'],
                                                           conn, self.username)

                        # Só mostra se tiver valor a pagar
                        if total_fatura < 0:
                            add_event(due_day, f"Fatura {card['name']}", total_fatura, 'Fatura')

        # 3. RECORRENTES (FIXOS)
        rec = conn.execute("""
            SELECT next_due_date, description, amount, type, frequency
            FROM recurring_transactions 
            WHERE Usuario = ? AND is_active = 1
        """, (self.username,)).fetchall()

        for r in rec:
            try:
                r_date = datetime.strptime(r['next_due_date'], '%Y-%m-%d').date()

                # Lógica para mostrar no mês atual mesmo se a data original for antiga
                display_day = None

                if r['frequency'] == 'monthly':
                    display_day = min(r_date.day, last_day)
                elif r['frequency'] == 'weekly':
                    # Complexo: calcular dias da semana neste mês. Simplificando:
                    pass
                elif r['frequency'] == 'daily':
                    # Mostraria em todos os dias? Melhor não poluir.
                    pass

                if display_day:
                    val = r['amount'] if r['type'] == 'income' else -abs(r['amount'])
                    add_event(display_day, r['description'] + " (Fixo)", val, 'Recorrente')
            except:
                pass

        # 4. TRANSAÇÕES REAIS (HISTÓRICO)
        # Mostra o que você JÁ pagou ou recebeu neste mês
        txs = conn.execute("""
            SELECT posted_date, description, amount 
            FROM transactions
            WHERE posted_date BETWEEN ? AND ? AND Usuario = ?
            AND raw_type != 'FATURA_PDF' -- Evita duplicar se já tivermos a projeção
        """, (start_date_month.isoformat(), end_date_month.isoformat(), self.username)).fetchall()

        for t in txs:
            try:
                d = int(t['posted_date'].split('-')[2])
                add_event(d, t['description'], t['amount'], 'Realizado')
            except:
                pass

        conn.close()

        # --- GRID DO CALENDÁRIO ---
        grid_container = ctk.CTkFrame(tab, fg_color="transparent")
        grid_container.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        days_header = ['DOM', 'SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SÁB']
        for i, d in enumerate(days_header):
            grid_container.columnconfigure(i, weight=1, uniform="days")
            lbl = ctk.CTkLabel(grid_container, text=d, font=ctk.CTkFont(size=13, weight="bold"), text_color="#AAAAAA")
            lbl.grid(row=0, column=i, pady=(0, 5), sticky="ew")

        cal_matrix = calendar.monthcalendar(year, month)

        for r in range(len(cal_matrix)):
            grid_container.rowconfigure(r + 1, weight=1, uniform="weeks")

        for row_idx, week in enumerate(cal_matrix):
            actual_row = row_idx + 1
            for col_idx, day in enumerate(week):
                if day == 0:
                    empty = ctk.CTkFrame(grid_container, fg_color="transparent", border_width=0)
                    empty.grid(row=actual_row, column=col_idx, sticky="nsew", padx=2, pady=2)
                    continue

                day_data = events_by_day.get(day, {'total': 0.0, 'items': []})
                total = day_data['total']

                is_today = (day == today.day and month == today.month and year == today.year)

                bg_color = "#232323"
                border_col = "#333333"
                border_wid = 1

                if is_today:
                    border_col = "#3498DB";
                    border_wid = 2;
                    bg_color = "#2C3E50"
                elif total > 0:
                    bg_color = "#1E2B23"
                elif total < 0:
                    bg_color = "#2B1E1E"

                day_card = ctk.CTkFrame(grid_container, fg_color=bg_color, border_width=border_wid,
                                        border_color=border_col, corner_radius=8)
                day_card.grid(row=actual_row, column=col_idx, sticky="nsew", padx=3, pady=3)

                day_card.bind("<Button-1>",
                              lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

                # Header do dia
                top_frame = ctk.CTkFrame(day_card, fg_color="transparent", height=25)
                top_frame.pack(fill="x", padx=8, pady=(5, 0))
                top_frame.bind("<Button-1>",
                               lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

                num_color = "#FFFFFF" if not is_today else "#3498DB"
                lbl_day = ctk.CTkLabel(top_frame, text=str(day), font=ctk.CTkFont(size=20, weight="bold"),
                                       text_color=num_color)
                lbl_day.pack(side="left", anchor="nw")
                lbl_day.bind("<Button-1>", lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

                # Bolinhas de status
                if day_data['items']:
                    body_frame = ctk.CTkFrame(day_card, fg_color="transparent")
                    body_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
                    body_frame.bind("<Button-1>",
                                    lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

                    # Total do dia
                    if abs(total) > 0:
                        color_tot = "#2ECC71" if total >= 0 else "#E74C3C"
                        lbl_tot = ctk.CTkLabel(body_frame, text=format_brl(total),
                                               font=ctk.CTkFont(size=11, weight="bold"), text_color=color_tot)
                        lbl_tot.pack(side="bottom", anchor="se")
                        lbl_tot.bind("<Button-1>",
                                     lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

                    # Indicadores (Fatura, Conta, Receita)
                    ind_frame = ctk.CTkFrame(body_frame, fg_color="transparent", height=10)
                    ind_frame.pack(side="bottom", anchor="sw")
                    ind_frame.bind("<Button-1>",
                                   lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

                    has_invoice = any(i['type'] == 'Fatura' for i in day_data['items'])
                    has_bill = any(i['type'] in ['Conta', 'Parcela'] for i in day_data['items'])

                    if has_invoice:
                        l = ctk.CTkLabel(ind_frame, text="💳", font=("Arial", 12))  # Ícone de cartão
                        l.pack(side="left", padx=1)
                        l.bind("<Button-1>",
                               lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))
                    elif has_bill:
                        l = ctk.CTkLabel(ind_frame, text="🔴", font=("Arial", 8), text_color="#E74C3C")
                        l.pack(side="left", padx=1)
                        l.bind("<Button-1>",
                               lambda e, d=day: self.open_day_details(d, month, year, events_by_day.get(d)))

    def open_day_details(self, day, month, year, data):
        """Abre janela modal com detalhes do dia"""
        if not data or not data['items']:
            # Se clicar num dia vazio, pode abrir para criar transação futura (opcional)
            # Por enquanto, apenas ignora ou mostra aviso
            return

        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        date_obj = date(year, month, day)
        date_str = date_obj.strftime('%d/%m/%Y')

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title(f"Detalhes: {date_str}")
        self.editor_window.geometry("400x500")
        self.editor_window.attributes("-topmost", True)

        # Header
        header = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=15)

        weekday = date_obj.strftime('%A').capitalize()  # Requer locale configurado no main
        # Fallback simples para dia da semana
        dias = ['Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado', 'Domingo']
        wd_pt = dias[date_obj.weekday()]

        ctk.CTkLabel(header, text=f"{wd_pt}, {day}", font=ctk.CTkFont(size=22, weight="bold")).pack(anchor="w")

        total = data['total']
        color_tot = COLOR_INCOME if total >= 0 else COLOR_EXPENSE
        ctk.CTkLabel(header, text=f"Balanço do dia: {format_brl(total)}",
                     font=ctk.CTkFont(size=14, weight="bold"), text_color=color_tot).pack(anchor="w")

        # Lista
        scroll = ctk.CTkScrollableFrame(self.editor_window)
        scroll.pack(fill="both", expand=True, padx=10, pady=10)

        for item in data['items']:
            card = ctk.CTkFrame(scroll, fg_color="#2b2b2b")
            card.pack(fill="x", pady=4)

            # Ícone baseado no tipo
            icon = "💸"
            if item['type'] == 'Realizado':
                icon = "✅"
            elif item['type'] == 'Recorrente':
                icon = "🔄"
            elif item['type'] == 'Conta':
                icon = "📅"

            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=8)

            ctk.CTkLabel(row, text=icon, width=30).pack(side="left")

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(info, text=item['desc'], font=ctk.CTkFont(weight="bold")).pack(anchor="w")
            ctk.CTkLabel(info, text=item['type'], font=ctk.CTkFont(size=10), text_color="gray").pack(anchor="w")

            cor = COLOR_INCOME if item['val'] >= 0 else COLOR_EXPENSE
            ctk.CTkLabel(row, text=format_brl(item['val']), text_color=cor, font=ctk.CTkFont(weight="bold")).pack(
                side="right")

        # Botão Fechar
        ctk.CTkButton(self.editor_window, text="Fechar", command=self.editor_window.destroy, fg_color="transparent",
                      border_width=1).pack(pady=10)


    # =============== BACKUP ======================
    def perform_auto_backup(self):
        """Cria backup automático do banco ao iniciar, mantendo os 5 mais recentes"""
        import shutil
        import glob

        backup_dir = os.path.join(DB_DIR, "backups")
        os.makedirs(backup_dir, exist_ok=True)

        # Nome do arquivo com timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"backup_planner_{timestamp}.db"
        backup_path = os.path.join(backup_dir, backup_filename)

        try:
            if os.path.exists(DB_PATH):
                shutil.copy2(DB_PATH, backup_path)
                print(f"Backup criado: {backup_filename}")

                # Limpeza: Manter apenas os 5 mais recentes
                list_of_files = glob.glob(os.path.join(backup_dir, "*.db"))
                list_of_files.sort(key=os.path.getmtime)  # Ordena por data

                while len(list_of_files) > 5:
                    oldest_file = list_of_files.pop(0)
                    os.remove(oldest_file)
                    print(f"Backup antigo removido: {oldest_file}")
        except Exception as e:
            print(f"Erro ao criar backup: {e}")

    # ===== Dashboard (V18.2 - Gráfico com Zoom Melhorado) =====

    def format_month_year_dashboard(self, event):
        """Aplica máscara MM/AAAA no campo de competência do dashboard"""
        # Pega o texto atual e remove caracteres não numéricos que não sejam a barra
        text = self.ed_chart_comp.get().replace("/", "").replace(".", "").replace("-", "")

        # Limita a 6 dígitos (MMAAAA)
        if len(text) > 6:
            text = text[:6]

        # Insere a barra após o segundo dígito
        if len(text) > 2:
            text = f"{text[:2]}/{text[2:]}"

        # Atualiza o campo
        self.ed_chart_comp.delete(0, "end")
        self.ed_chart_comp.insert(0, text)

    def build_dashboard(self):
        tab = self.tabs["Dashboard"]
        for w in tab.winfo_children(): w.destroy()

        # Configuração do Grid Principal
        tab.grid_columnconfigure((0, 1), weight=1)
        tab.grid_rowconfigure(1, weight=0) # Altura fixa para o frame de contas
        tab.grid_rowconfigure(2, weight=1) # Expande o resto (fluxo e gráfico)

        # --- Título ---
        title = ctk.CTkLabel(tab, text="📊 Dashboard",
                             font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=24, weight=FONT_WEIGHT_BOLD))
        title.grid(row=0, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="w")

        # --- ÁREA DE CONTAS (Scroll Horizontal) ---
        self.dash_accounts_frame = ctk.CTkScrollableFrame(tab, orientation="horizontal", height=150, fg_color="transparent")
        self.dash_accounts_frame.grid(row=1, column=0, columnspan=2, padx=10, pady=5, sticky="new")

        # --- ÁREA DE FLUXO DE CAIXA ---
        self.dash_flow_frame = ctk.CTkFrame(tab)
        self.dash_flow_frame.grid(row=2, column=0, padx=(10, 5), pady=10, sticky="nsew")

        self.lbl_flow_title = ctk.CTkLabel(self.dash_flow_frame, text="📈 Fluxo de Caixa (Últimos 12 Meses)",
                                           font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=16,
                                                            weight=FONT_WEIGHT_BOLD))
        self.lbl_flow_title.pack(padx=15, pady=15, anchor="w")

        self.lbl_flow_data = ctk.CTkLabel(self.dash_flow_frame, text="Carregando...",
                                          anchor="w", justify="left",
                                          font=ctk.CTkFont(family=FONT_FAMILY_MONOSPACE, size=FONT_SIZE_SM))
        self.lbl_flow_data.pack(padx=15, pady=(0, 15), fill="x", anchor="w")

        # --- ÁREA DO GRÁFICO ---
        self.dash_graph_frame = ctk.CTkFrame(tab)
        self.dash_graph_frame.grid(row=2, column=1, padx=(5, 10), pady=10, sticky="nsew")

        # Header do Gráfico (Título e Filtros)
        graph_title_frame = ctk.CTkFrame(self.dash_graph_frame, fg_color="transparent")
        graph_title_frame.pack(fill="x", padx=15, pady=15)

        ctk.CTkLabel(graph_title_frame, text="📊 Gastos",
                     font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=16, weight=FONT_WEIGHT_BOLD)).pack(side="left", anchor="w")

        # Frame de Filtros (Direita)
        filter_frame = ctk.CTkFrame(graph_title_frame, fg_color="transparent")
        filter_frame.pack(side="right", anchor="e")

        # 1. Tipo de Gráfico
        self.cmb_chart_type = ctk.CTkOptionMenu(
            filter_frame,
            values=["Por Categoria", "Por Prioridade"],
            command=self.manual_refresh_chart,
            width=120,
            font=ctk.CTkFont(size=11)
        )
        self.cmb_chart_type.set("Por Categoria")
        self.cmb_chart_type.pack(side="left", padx=(0, 5))

        # 2. Competência Manual (MM/AAAA)
        self.ed_chart_comp = ctk.CTkEntry(filter_frame, placeholder_text="MM/AAAA", width=80, font=ctk.CTkFont(size=11))
        self.ed_chart_comp.pack(side="left", padx=(0, 5))
        self.ed_chart_comp.bind("<KeyRelease>", self.format_month_year_dashboard)
        self.ed_chart_comp.bind("<Return>", self.manual_refresh_chart)

        # 3. Período Rápido
        self.cmb_chart_period = ctk.CTkOptionMenu(
            filter_frame,
            values=["Últimos 30 dias", "Este Mês", "Mês Passado", "Últimos 3 meses"],
            command=self.manual_refresh_chart,
            width=120,
            font=ctk.CTkFont(size=11)
        )
        self.cmb_chart_period.set("Últimos 30 dias")
        self.cmb_chart_period.pack(side="left", padx=(0, 5))

        # --- BOTÃO ATUALIZAR (MODIFICADO) ---
        ctk.CTkButton(graph_title_frame,
                      text="Atualizar 🔄",
                      width=110,  # Aumentado
                      height=32,  # Altura confortável
                      font=ctk.CTkFont(size=12, weight="bold"),
                      command=self.manual_refresh_chart).pack(side="right", anchor="e", padx=(5,0))

        # Área do Canvas do Matplotlib
        self.chart_canvas_frame = ctk.CTkFrame(self.dash_graph_frame, fg_color="transparent")
        self.chart_canvas_frame.pack(fill="both", expand=True, padx=10, pady=10)

        ctk.CTkLabel(self.chart_canvas_frame, text="Clique em 'Atualizar' para carregar.",
                     font=ctk.CTkFont(family=FONT_FAMILY_PRIMARY, size=FONT_SIZE_MD)).pack(expand=True)

    def refresh_dashboard(self):
        conn = get_conn()

        # Processa investimento automático antes de atualizar
        self.process_auto_investment()

        # Limpa o frame de contas
        for w in self.dash_accounts_frame.winfo_children():
            w.destroy()

        accounts = get_accounts_with_balance_cached(conn, self.username)
        if not accounts:
            ctk.CTkLabel(self.dash_accounts_frame, text="Nenhuma conta cadastrada.").pack(padx=20, pady=20)
        else:
            col = 0
            for acc in accounts:
                # Opcional: Filtrar cartões se desejar, ou mostrar tudo.
                # Aqui removemos cartões do resumo superior conforme padrão anterior
                if acc['type'] in ['cartão_credito']:
                    continue

                # Cria o card da conta
                # width fixo ajuda a manter a uniformidade no scroll horizontal
                card = ctk.CTkFrame(self.dash_accounts_frame, corner_radius=12, width=220, height=120)
                card.grid(row=0, column=col, padx=10, pady=5)
                card.grid_propagate(False)  # Garante que o tamanho do card seja respeitado

                # Ícone
                icon = "💳" if acc['type'] == 'corrente' else "💰" if 'investimento' in acc['type'] else "🏦"

                ctk.CTkLabel(card, text=f"{icon} {acc['name']}",
                             font=ctk.CTkFont(size=16, weight="bold")).pack(padx=15, pady=(15, 2), anchor="w")

                ctk.CTkLabel(card, text=acc['institution'],
                             font=ctk.CTkFont(size=12, weight="normal"),
                             text_color="gray").pack(padx=15, pady=0, anchor="w")

                saldo_color = COLOR_INCOME if acc['Saldo'] >= 0 else COLOR_EXPENSE
                ctk.CTkLabel(card, text=format_brl(acc['Saldo']),
                             font=ctk.CTkFont(size=20, weight="bold"),
                             text_color=saldo_color).pack(padx=15, pady=(5, 5), anchor="w")

                if 'investimento' in acc['type'] and acc['investment_rate_annual'] > 0:
                    ctk.CTkLabel(card, text=f"{acc['investment_rate_annual']}% a.a.", font=ctk.CTkFont(size=10)).pack(
                        padx=15, anchor="w")

                col += 1

        # Fluxo de Caixa
        flow = get_cashflow_monthly(conn, self.username)
        if not flow:
            self.lbl_flow_data.configure(text="Nenhum fluxo de caixa registrado.")
        else:
            lines = ["Competência | Entradas | Saídas | Líquido"]
            lines.append("--------------------------------------------------")
            for r in flow:
                competencia = format_month_year(r['Competência'])
                lines.append(
                    f"{competencia} | {format_brl(r['Entradas']):>13} | {format_brl(r['Saídas']):>13} | {format_brl(r['Líquido']):>13}")
            self.lbl_flow_data.configure(text="\n".join(lines), font=ctk.CTkFont(family="monospace", size=13))

        conn.close()

    def manual_refresh_chart(self, event=None):
        conn = get_conn()
        self.refresh_dashboard_chart(conn)
        conn.close()

    def refresh_dashboard_chart(self, conn):
        for w in self.chart_canvas_frame.winfo_children():
            w.destroy()

        if not HAS_MATPLOTLIB:
            ctk.CTkLabel(self.chart_canvas_frame, text="Matplotlib não instalado.", text_color=COLOR_WARN).pack(
                expand=True)
            return

        try:
            # 1. --- LOGICA DE DATAS (Prioridade para o campo manual) ---
            comp_manual = self.ed_chart_comp.get().strip()
            period = self.cmb_chart_period.get()
            chart_mode = self.cmb_chart_type.get()
            today = date.today()

            title_suffix = ""

            # Se digitou algo no formato MM/AAAA (7 chars)
            if len(comp_manual) == 7:
                try:
                    month, year = map(int, comp_manual.split('/'))
                    start_date = date(year, month, 1)
                    # Calcular último dia do mês
                    if month == 12:
                        end_date = date(year + 1, 1, 1) - timedelta(days=1)
                    else:
                        end_date = date(year, month + 1, 1) - timedelta(days=1)
                    title_suffix = f" ({comp_manual})"
                except:
                    # Se data inválida, fallback para o combo
                    messagebox.showwarning("Aviso", "Data inválida no filtro. Usando período padrão.")
                    start_date = today - timedelta(days=30);
                    end_date = today
            else:
                # Lógica do Combo
                if period == "Últimos 30 dias":
                    start_date = today - timedelta(days=30);
                    end_date = today
                    title_suffix = " (30d)"
                elif period == "Este Mês":
                    start_date = today.replace(day=1);
                    end_date = today
                    title_suffix = " (Mês Atual)"
                elif period == "Mês Passado":
                    end_date = today.replace(day=1) - timedelta(days=1)
                    start_date = end_date.replace(day=1)
                    title_suffix = " (Mês Passado)"
                elif period == "Últimos 3 meses":
                    start_date = today - timedelta(days=90);
                    end_date = today
                    title_suffix = " (90d)"
                else:
                    start_date = today - timedelta(days=30);
                    end_date = today

            # 2. --- BUSCA DE DADOS (Categoria ou Prioridade) ---
            if chart_mode == "Por Categoria":
                raw_data = get_expenses_by_category(conn, start_date.isoformat(), end_date.isoformat(), self.username)
                data = [{'label': row['category_name'], 'total': row['total']} for row in raw_data]
            else:
                # Query Agrupada por Prioridade (Expense Type)
                res = conn.execute("""
                    SELECT 
                        COALESCE(et.name, 'Não Classificado') as label,
                        SUM(-t.amount) as total
                    FROM transactions t
                    LEFT JOIN expense_types et ON t.expense_type_id = et.id
                    JOIN accounts a ON t.account_id = a.id
                    WHERE 
                        t.amount < 0 
                        AND a.type IN ('corrente', 'poupança', 'outro', 'cartão_credito')
                        AND t.posted_date BETWEEN ? AND ?
                        AND a.Usuario = ?
                    GROUP BY label
                    HAVING total > 0
                    ORDER BY total DESC
                """, (start_date.isoformat(), end_date.isoformat(), self.username)).fetchall()
                data = [{'label': row['label'], 'total': row['total']} for row in res]

            if not data:
                ctk.CTkLabel(self.chart_canvas_frame, text=f"Sem dados de despesas: {title_suffix}").pack(expand=True)
                return

            # 3. --- PLOTAGEM DO GRÁFICO ---
            labels = [row['label'] for row in data]
            sizes = [row['total'] for row in data]
            colors = ['#E74C3C', '#F39C12', '#F1C40F', '#2ECC71', '#3498DB', '#9B59B6', '#E67E22', '#1ABC9C']
            bg_color = "#323232"

            fig = Figure(figsize=(6, 5), dpi=100)
            fig.patch.set_facecolor(bg_color)
            ax = fig.add_subplot(111)
            ax.set_facecolor(bg_color)

            wedges, texts, autotexts = ax.pie(
                sizes, autopct='%1.1f%%', startangle=90, pctdistance=0.85,
                labeldistance=1.1, colors=colors,
                wedgeprops={'width': 0.4, 'edgecolor': bg_color}
            )

            for text in texts: text.set_color('white'); text.set_fontsize(10)
            for autotext in autotexts: autotext.set_color('black'); autotext.set_fontsize(9); autotext.set_weight(
                'bold')

            # Legenda
            legend_patches = []
            for i, label in enumerate(labels):
                legend_patches.append(
                    mpatches.Patch(color=colors[i % len(colors)], label=f"{label}: {format_brl(sizes[i])}"))

            ax.legend(handles=legend_patches, loc='center left', bbox_to_anchor=(1, 0, 0.5, 1),
                      facecolor=bg_color, edgecolor=bg_color, labelcolor='white', fontsize=10)

            ax.set_title(f"{chart_mode}{title_suffix}", color='white', fontsize=14, pad=20)
            ax.axis('equal')
            fig.tight_layout(pad=2)

            canvas = FigureCanvasTkAgg(fig, master=self.chart_canvas_frame)
            canvas.draw()

            # 4. --- LÓGICA DE ZOOM E CLIQUE ---

            def on_scroll(event):
                """Zoom focado na posição do mouse"""
                base_scale = 1.2
                if event.button == 'up':
                    # Roda para Cima = Zoom IN (Aproxima) = Diminui os limites
                    scale_factor = 1 / base_scale
                elif event.button == 'down':
                    # Roda para Baixo = Zoom OUT (Afasta) = Aumenta os limites
                    scale_factor = base_scale
                else:
                    return

                # Limites atuais
                xlim = ax.get_xlim()
                ylim = ax.get_ylim()

                # Posição do mouse nos dados
                xdata = event.xdata
                ydata = event.ydata

                if xdata is None or ydata is None: return

                # Largura/Altura atual
                cur_width = xlim[1] - xlim[0]
                cur_height = ylim[1] - ylim[0]

                # Nova Largura/Altura
                new_width = cur_width * scale_factor
                new_height = cur_height * scale_factor

                # Posição relativa do mouse (0.0 a 1.0 dentro do eixo)
                relx = (xdata - xlim[0]) / cur_width
                rely = (ydata - ylim[0]) / cur_height

                # Novos limites calculados para manter o mouse na mesma posição relativa
                ax.set_xlim([xdata - new_width * relx, xdata + new_width * (1 - relx)])
                ax.set_ylim([ydata - new_height * rely, ydata + new_height * (1 - rely)])

                canvas.draw()

            def on_chart_click(event):
                """Clique na fatia abre detalhes"""
                if event.inaxes == ax:
                    for i, wedge in enumerate(wedges):
                        if wedge.contains_point([event.x, event.y]):
                            selected_label = labels[i]
                            # Chama o modal de detalhes (função definida anteriormente)
                            self.open_chart_details(selected_label, start_date, end_date, chart_mode)
                            break

            # Conecta os eventos
            canvas.mpl_connect('scroll_event', on_scroll)
            canvas.mpl_connect('button_press_event', on_chart_click)

            # 5. --- BOTÃO RESETAR ZOOM ---
            def reset_zoom():
                ax.axis('equal')  # Restaura proporção
                ax.relim()  # Recalcula limites dos dados
                ax.autoscale_view()
                canvas.draw()

            btn_frame = ctk.CTkFrame(self.chart_canvas_frame, fg_color="transparent")
            btn_frame.pack(side="bottom", fill="x", padx=10, pady=5)
            ctk.CTkButton(btn_frame, text="Resetar Zoom", width=100, height=24,
                          font=ctk.CTkFont(size=11), command=reset_zoom).pack(side="right")

            # Empacota o canvas
            canvas.get_tk_widget().pack(side="top", fill="both", expand=True)

        except Exception as e:
            ctk.CTkLabel(self.chart_canvas_frame, text=f"Erro ao gerar gráfico: {e}", text_color=COLOR_EXPENSE).pack(
                expand=True)
            print(f"Erro ao gerar gráfico: {e}")

    def open_chart_details(self, filter_value, start_date, end_date, mode):
        """V19: Abre modal com detalhes dos gastos filtrados e botão EDITAR"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title(f"Detalhes: {filter_value}")
        self.editor_window.geometry("900x600")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)

        conn = get_conn()

        # Define a query baseada no modo (Categoria ou Prioridade)
        if mode == "Por Categoria":
            # Filtra por categoria
            query = """
                SELECT t.id, t.posted_date, t.description, t.amount, a.name AS account_name, 
                       c.name as cat_name, et.name as prio_name
                FROM transactions t
                JOIN accounts a ON a.id = t.account_id
                LEFT JOIN categories c ON c.id = t.category_id
                LEFT JOIN expense_types et ON et.id = t.expense_type_id
                WHERE (c.name = ? OR (? = 'Desconhecido' AND c.name IS NULL))
                  AND t.amount < 0 
                  AND t.posted_date BETWEEN ? AND ?
                  AND a.Usuario = ?
                ORDER BY t.posted_date DESC
            """
        else:
            # Filtra por Prioridade
            query = """
                SELECT t.id, t.posted_date, t.description, t.amount, a.name AS account_name,
                       c.name as cat_name, et.name as prio_name
                FROM transactions t
                JOIN accounts a ON a.id = t.account_id
                LEFT JOIN categories c ON c.id = t.category_id
                LEFT JOIN expense_types et ON et.id = t.expense_type_id
                WHERE (et.name = ? OR (? = 'Não Classificado' AND et.name IS NULL))
                  AND t.amount < 0 
                  AND t.posted_date BETWEEN ? AND ?
                  AND a.Usuario = ?
                ORDER BY t.posted_date DESC
            """

        transactions = conn.execute(query, (filter_value, filter_value, start_date.isoformat(), end_date.isoformat(),
                                            self.username)).fetchall()
        conn.close()

        # Header
        header = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=10)

        period_str = f"{start_date.strftime('%d/%m/%Y')} a {end_date.strftime('%d/%m/%Y')}"
        ctk.CTkLabel(header, text=period_str, font=ctk.CTkFont(size=14), text_color="gray").pack(side="left")

        total = sum(-tx['amount'] for tx in transactions)
        ctk.CTkLabel(header, text=format_brl(total), font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=COLOR_EXPENSE).pack(side="right")

        # Lista
        scroll_frame = ctk.CTkScrollableFrame(self.editor_window)
        scroll_frame.pack(fill="both", expand=True, padx=10, pady=10)

        if not transactions:
            ctk.CTkLabel(scroll_frame, text="Nenhuma transação encontrada.").pack(padx=10, pady=20)
            return

        for tx in transactions:
            row_frame = ctk.CTkFrame(scroll_frame)
            row_frame.pack(fill="x", padx=5, pady=4)
            row_frame.grid_columnconfigure(1, weight=1)

            date_str = datetime.strptime(tx['posted_date'], '%Y-%m-%d').strftime('%d/%m')

            # Data
            ctk.CTkLabel(row_frame, text=date_str, width=50, font=ctk.CTkFont(size=12), text_color="gray").grid(row=0,
                                                                                                                column=0,
                                                                                                                padx=5,
                                                                                                                pady=8)

            # Descrição + Info
            info_frame = ctk.CTkFrame(row_frame, fg_color="transparent")
            info_frame.grid(row=0, column=1, sticky="w", padx=5, pady=2)

            ctk.CTkLabel(info_frame, text=tx['description'], font=ctk.CTkFont(size=14)).pack(anchor="w")

            aux_text = f"{tx['cat_name'] or 'S/ Cat'} | {tx['prio_name'] or 'S/ Prio'} | {tx['account_name']}"
            ctk.CTkLabel(info_frame, text=aux_text, font=ctk.CTkFont(size=11), text_color="gray").pack(anchor="w")

            # Valor
            amount_str = format_brl(tx['amount'])
            ctk.CTkLabel(row_frame, text=amount_str, width=100, font=ctk.CTkFont(size=14, weight="bold"),
                         text_color=COLOR_EXPENSE).grid(row=0, column=2, padx=5, pady=8, sticky="e")

            # Botão Editar
            def edit_action(tid=tx['id']):
                self.editor_window.destroy()  # Fecha o modal de detalhes
                self.editor_window = None  # Limpa referência
                self.open_tx_editor(tid)  # Abre editor

            ctk.CTkButton(row_frame, text="Editar", width=60, height=24, command=edit_action).grid(row=0, column=3,
                                                                                                   padx=10)

    # ===== Transações (V18.2 - Com Filtros Avançados) =====
    def build_transactions(self):
        tab = self.tabs["Transações"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(2, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")

        title = ctk.CTkLabel(top_frame, text="Transações Recentes",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(side="left", anchor="w")

        # --- BOTÕES ---
        ctk.CTkButton(top_frame, text="Adicionar Transação", command=self.open_tx_editor).pack(side="right",
                                                                                               padx=(10, 0))

        ctk.CTkButton(top_frame, text="Recarregar", command=lambda: self.refresh_transactions(clear_list=True),
                      fg_color="transparent", border_width=1).pack(side="right", padx=(10, 0))

        # NOVO BOTÃO DE IA
        ctk.CTkButton(top_frame, text="✨ IA: Categorizar",
                      fg_color="#8E44AD", hover_color="#9B59B6",  # Roxo para destacar IA
                      command=self.run_auto_categorization).pack(side="right")
        # --------------

        # Filtros (Mantidos igual)
        filter_frame = ctk.CTkFrame(tab, fg_color="transparent")
        filter_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")
        filter_frame.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)

        ctk.CTkLabel(filter_frame, text="Descrição:", font=ctk.CTkFont(size=12)).grid(row=0, column=0, sticky="w",
                                                                                      padx=5)
        self.filter_desc = ctk.CTkEntry(filter_frame, placeholder_text="Buscar...")
        self.filter_desc.grid(row=1, column=0, sticky="ew", padx=5)
        self.filter_desc.bind("<KeyRelease>", lambda e: self.apply_filters())

        ctk.CTkLabel(filter_frame, text="Categoria:", font=ctk.CTkFont(size=12)).grid(row=0, column=1, sticky="w",
                                                                                      padx=5)
        conn = get_conn()
        categories = get_all_categories_kv(conn, kind='all', usuario=self.username)
        conn.close()
        self.filter_category = ctk.CTkOptionMenu(filter_frame, values=["Todas"] + list(categories.keys()))
        self.filter_category.grid(row=1, column=1, sticky="ew", padx=5)
        self.filter_category.set("Todas")
        self.filter_category.configure(command=lambda e: self.apply_filters())

        ctk.CTkLabel(filter_frame, text="Tipo:", font=ctk.CTkFont(size=12)).grid(row=0, column=2, sticky="w", padx=5)
        self.filter_type = ctk.CTkOptionMenu(filter_frame, values=["Todos", "Entrada", "Saída"])
        self.filter_type.grid(row=1, column=2, sticky="ew", padx=5)
        self.filter_type.set("Todos")
        self.filter_type.configure(command=lambda e: self.apply_filters())

        ctk.CTkLabel(filter_frame, text="Conta:", font=ctk.CTkFont(size=12)).grid(row=0, column=3, sticky="w", padx=5)
        conn = get_conn()
        accounts = get_all_accounts_kv(conn, usuario=self.username)
        conn.close()
        self.filter_account = ctk.CTkOptionMenu(filter_frame, values=["Todas"] + list(accounts.keys()))
        self.filter_account.grid(row=1, column=3, sticky="ew", padx=5)
        self.filter_account.set("Todas")
        self.filter_account.configure(command=lambda e: self.apply_filters())

        ctk.CTkButton(filter_frame, text="Limpar Filtros", command=self.clear_filters,
                      fg_color="transparent", border_width=1).grid(row=1, column=4, sticky="ew", padx=5)

        self.tx_scroll_frame = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        self.tx_scroll_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="nsew")

        self.tx_footer_frame = ctk.CTkFrame(tab, fg_color="transparent")
        self.tx_footer_frame.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.btn_load_more_tx = ctk.CTkButton(self.tx_footer_frame, text="Carregar Mais",
                                              command=self.load_more_transactions)
        self.btn_load_more_tx.pack(expand=True, fill="x", padx=50)

    def run_auto_categorization(self):
        """
        Categorização Híbrida:
        1. Aplica Memória (Histórico exato) automaticamente.
        2. O que sobrar, pergunta para a IA.
        3. Abre janela INTERATIVA para o usuário confirmar as sugestões da IA.
        """
        conn = get_conn()

        # 1. Identificar transações sem categoria
        unk_row = conn.execute(
            "SELECT id FROM categories WHERE name IN ('Desconhecido', 'Outros', 'Ajuste de Saldo') AND Usuario=?",
            (self.username,)).fetchall()
        unk_ids = [str(r['id']) for r in unk_row]
        unk_clause = f"OR category_id IN ({','.join(unk_ids)})" if unk_ids else ""

        query = f"""
            SELECT id, description, amount, posted_date
            FROM transactions 
            WHERE (category_id IS NULL {unk_clause}) 
            AND Usuario = ?
            LIMIT 50
        """
        to_categorize = conn.execute(query, (self.username,)).fetchall()

        if not to_categorize:
            messagebox.showinfo("IA", "Tudo organizado! Nenhuma transação pendente.")
            conn.close()
            return

        cats_kv = get_all_categories_kv(conn, kind='all', usuario=self.username)
        conn.close()  # Fecha conexão para reabrir depois

        # Listas de processamento
        auto_applied_count = 0
        tx_for_ai = []

        # Janela de progresso
        progress = ctk.CTkToplevel(self)
        progress.geometry("300x100")
        progress.title("Processando...")
        progress.attributes("-topmost", True)
        lbl_prog = ctk.CTkLabel(progress, text="Verificando histórico...")
        lbl_prog.pack(expand=True)
        self.update()

        # --- FASE 1: MEMÓRIA (Automático) ---
        conn = get_conn()  # Reabre
        for row in to_categorize:
            clean_desc = re.sub(r'\s*\(\d+/\d+\).*', '', row['description']).strip()
            clean_desc = re.sub(r'\s+\d+$', '', clean_desc).strip()

            history = conn.execute(f"""
                SELECT c.name, c.id
                FROM transactions t
                JOIN categories c ON t.category_id = c.id
                WHERE t.description LIKE ? AND t.Usuario = ?
                AND c.name NOT IN ('Desconhecido', 'Outros', 'Ajuste de Saldo')
                ORDER BY t.id DESC LIMIT 1
            """, (f"{clean_desc}%", self.username)).fetchone()

            if history:
                # Confiança total no histórico -> Aplica direto
                conn.execute("UPDATE transactions SET category_id = ? WHERE id = ?", (history['id'], row['id']))
                auto_applied_count += 1
            else:
                # Sem histórico -> Manda pra IA
                tx_for_ai.append(dict(row))

        conn.commit()
        conn.close()

        # --- FASE 2: CONSULTA IA ---
        ai_suggestions = []
        if tx_for_ai:
            lbl_prog.configure(text=f"Consultando IA para {len(tx_for_ai)} itens...")
            self.update()

            # Chama Gemini (Lote de 30 para segurança)
            batch = tx_for_ai[:30]
            results = self.gemini_ai.categorize_transactions(batch, cats_kv)

            # Cruza resultados com dados originais
            for tx in batch:
                suggested_cat = "Outros"
                # Tenta achar a sugestão da IA
                for res in results:
                    if res.get('id') == tx['id']:
                        suggested_cat = res.get('category_name', 'Outros')
                        break

                ai_suggestions.append({
                    'id': tx['id'],
                    'desc': tx['description'],
                    'amount': tx['amount'],
                    'date': tx['posted_date'],
                    'suggested_cat': suggested_cat
                })

        progress.destroy()

        # --- FASE 3: JANELA DE REVISÃO (INTERATIVA) ---
        if ai_suggestions:
            self.open_categorization_review(ai_suggestions, cats_kv)
        elif auto_applied_count > 0:
            self.refresh_transactions(clear_list=True)
            messagebox.showinfo("Sucesso",
                                f"{auto_applied_count} transações categorizadas pelo histórico automaticamente!")
        else:
            messagebox.showinfo("Info", "A IA não conseguiu sugerir categorias para os itens restantes.")

    def open_categorization_review(self, suggestions, cats_kv):
        """Janela estilo 'Chat' para revisar sugestões da IA"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("🤖 Assistente de Categorização")
        self.editor_window.geometry("700x600")
        self.editor_window.attributes("-topmost", True)

        # Header com tom de conversa
        header = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=15)

        ctk.CTkLabel(header, text="🤖", font=ctk.CTkFont(size=30)).pack(side="left", padx=(0, 10))
        msg = f"Analisei {len(suggestions)} transações novas.\nAqui estão minhas sugestões. Você concorda?"
        ctk.CTkLabel(header, text=msg, font=ctk.CTkFont(size=16), justify="left").pack(side="left")

        # Área de Scroll
        scroll = ctk.CTkScrollableFrame(self.editor_window)
        scroll.pack(fill="both", expand=True, padx=15, pady=5)

        # Lista de categorias para os Dropdowns
        cat_names = sorted(list(cats_kv.keys()))

        # Dicionário para guardar os widgets de seleção (OptionMenus)
        self.review_selections = {}

        for item in suggestions:
            row = ctk.CTkFrame(scroll)
            row.pack(fill="x", pady=5)

            # Info Esquerda
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", padx=10, fill="x", expand=True)

            dt = datetime.strptime(item['date'], '%Y-%m-%d').strftime('%d/%m')
            ctk.CTkLabel(info, text=f"{dt} | {item['desc']}", font=ctk.CTkFont(weight="bold")).pack(anchor="w")

            color = COLOR_EXPENSE if item['amount'] < 0 else COLOR_INCOME
            ctk.CTkLabel(info, text=format_brl(item['amount']), text_color=color, font=ctk.CTkFont(size=12)).pack(
                anchor="w")

            # Sugestão Direita (Dropdown)
            action_frame = ctk.CTkFrame(row, fg_color="transparent")
            action_frame.pack(side="right", padx=10)

            ctk.CTkLabel(action_frame, text="Categoria:", font=ctk.CTkFont(size=10)).pack(anchor="w")

            cmb = ctk.CTkOptionMenu(action_frame, values=cat_names, width=160)
            # Tenta selecionar a sugestão da IA, se existir na lista
            if item['suggested_cat'] in cat_names:
                cmb.set(item['suggested_cat'])
            else:
                cmb.set("Outros")  # Fallback

            cmb.pack()

            # Guarda referência: ID da transação -> Widget do Combo
            self.review_selections[item['id']] = cmb

        # Footer com Botão de Confirmação
        footer = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        footer.pack(fill="x", padx=20, pady=20)

        def confirm_all():
            conn = get_conn()
            count = 0
            for tx_id, cmb_widget in self.review_selections.items():
                cat_name = cmb_widget.get()
                cat_id = cats_kv.get(cat_name)
                if cat_id:
                    conn.execute("UPDATE transactions SET category_id = ? WHERE id = ?", (cat_id, tx_id))
                    count += 1
            conn.commit()
            conn.close()

            self.editor_window.destroy()
            self.refresh_transactions(clear_list=True)
            messagebox.showinfo("Pronto!", f"{count} transações classificadas com sucesso.")

        ctk.CTkButton(footer, text="✅ Confirmar Tudo", command=confirm_all,
                      height=40, font=ctk.CTkFont(weight="bold", size=14),
                      fg_color=COLOR_INCOME, hover_color="#27AE60").pack(fill="x")
    def apply_filters(self):
        """Aplica os filtros e recarrega as transações"""
        self.refresh_transactions(clear_list=True)

    def clear_filters(self):
        """Limpa todos os filtros"""
        self.filter_desc.delete(0, "end")
        self.filter_category.set("Todas")
        self.filter_type.set("Todos")
        self.filter_account.set("Todas")
        self.refresh_transactions(clear_list=True)

    def refresh_transactions(self, clear_list=False):
        if clear_list:
            for w in self.tx_scroll_frame.winfo_children():
                w.destroy()
            self.transaction_page = 0
            self.current_transaction_date_header = None
            self.btn_load_more_tx.configure(text="Carregar Mais", state="normal")

        self.load_more_transactions()

    def load_more_transactions(self):
        try:
            limit = 50
            offset = self.transaction_page * limit

            # Aplicar filtros
            desc_filter = self.filter_desc.get().strip()
            category_filter = self.filter_category.get()
            type_filter = self.filter_type.get()
            account_filter = self.filter_account.get()

            transactions = get_transactions_filtered(
                limit=limit, offset=offset,
                desc_filter=desc_filter,
                category_filter=category_filter,
                type_filter=type_filter,
                account_filter=account_filter,
                usuario=self.username
            )

            if not transactions:
                self.btn_load_more_tx.configure(text="Fim das transações", state="disabled")
                if offset == 0:
                    ctk.CTkLabel(self.tx_scroll_frame,
                                 text="Nenhuma transação encontrada com os filtros aplicados.").pack(padx=10, pady=10)
                return

            for tx in transactions:
                tx_date = tx['posted_date']
                if tx_date != self.current_transaction_date_header:
                    self.create_date_header(self.tx_scroll_frame, tx_date)
                    self.current_transaction_date_header = tx_date
                self.create_transaction_row(self.tx_scroll_frame, tx)

            self.transaction_page += 1
            if len(transactions) < limit:
                self.btn_load_more_tx.configure(text="Fim das transações", state="disabled")

        except Exception as e:
            ctk.CTkLabel(self.tx_scroll_frame, text=f"Erro ao carregar transações: {e}").pack(padx=10, pady=10)

    def create_date_header(self, master, date_str):
        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
            if date_obj == date.today():
                formatted_date = f"Hoje, {date_obj.strftime('%d/%m/%Y')}"
            elif date_obj == date.today() - timedelta(days=1):
                formatted_date = f"Ontem, {date_obj.strftime('%d/%m/%Y')}"
            else:
                formatted_date = date_obj.strftime('%d/%m/%Y')
        except Exception:
            formatted_date = date_str

        header_frame = ctk.CTkFrame(master, fg_color="transparent")
        header_frame.pack(fill="x", padx=5, pady=(15, 5))
        ctk.CTkLabel(header_frame, text=formatted_date, font=ctk.CTkFont(size=15, weight="bold"),
                     text_color="gray").pack(anchor="w")
        ctk.CTkFrame(header_frame, height=1, fg_color="#333333").pack(fill="x", pady=(2, 0))

    def create_transaction_row(self, master, tx):
        tx_id = tx['id']
        row_frame = ctk.CTkFrame(master)
        row_frame.pack(fill="x", padx=5, pady=4)
        row_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(row_frame, text=tx['account_name'], width=150, font=ctk.CTkFont(size=12), text_color="gray").grid(
            row=0, column=0, padx=10, pady=8, sticky="w")

        desc_frame = ctk.CTkFrame(row_frame, fg_color="transparent")
        desc_frame.grid(row=0, column=1, padx=10, pady=0, sticky="w")
        ctk.CTkLabel(desc_frame, text=tx['description'], font=ctk.CTkFont(size=14)).pack(anchor="w")

        cat_name = tx['category_name'] or "Sem Categoria"
        cat_color = "gray" if cat_name == "Sem Categoria" else "#3498DB"
        if cat_name == "Desconhecido":
            cat_color = COLOR_WARN
        ctk.CTkLabel(desc_frame, text=cat_name, font=ctk.CTkFont(size=11), text_color=cat_color).pack(anchor="w")

        amount_str = format_brl(tx['amount'])
        amount_color = COLOR_INCOME if tx['amount'] >= 0 else COLOR_EXPENSE
        ctk.CTkLabel(row_frame, text=amount_str, width=120, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=amount_color).grid(row=0, column=2, padx=10, pady=8, sticky="e")

        ctk.CTkButton(
            row_frame, text="Editar", width=60,
            command=lambda tx_id=tx_id: self.open_tx_editor(tx_id)
        ).grid(row=0, column=3, padx=10, pady=5)

    # ===== Editor de Transação =====
    def open_tx_editor(self, tx_id=None):
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)
        self.editor_window.geometry("500x580")

        self.editor_tx_id = tx_id
        conn = get_conn()

        # Carregar dados auxiliares
        accounts_kv = get_all_accounts_kv(conn, self.username)
        categories_kv = get_all_categories_kv(conn, usuario=self.username)

        # Carregar Tipos de Despesa (Prioridades)
        expense_types = conn.execute("SELECT id, name FROM expense_types WHERE Usuario = ? ORDER BY priority",
                                     (self.username,)).fetchall()
        self.exp_types_map = {row['name']: row['id'] for row in expense_types}
        self.exp_types_map_inv = {v: k for k, v in self.exp_types_map.items()}

        self.account_map = accounts_kv
        self.account_map_inv = {v: k for k, v in accounts_kv.items()}
        self.category_map = categories_kv
        self.category_map_inv = {v: k for k, v in categories_kv.items()}

        form = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        form.pack(padx=20, pady=20, fill="both", expand=True)

        # Campo Data
        row1 = ctk.CTkFrame(form, fg_color="transparent")
        row1.pack(fill="x", pady=5)
        ctk.CTkLabel(row1, text="Data", width=80).pack(side="left", padx=5)
        self.ed_tx_date = ctk.CTkEntry(row1, placeholder_text="DD/MM/AAAA")
        self.ed_tx_date.pack(side="left", fill="x", expand=True)

        # Campo Descrição
        row2 = ctk.CTkFrame(form, fg_color="transparent")
        row2.pack(fill="x", pady=5)
        ctk.CTkLabel(row2, text="Descrição", width=80).pack(side="left", padx=5)
        self.ed_tx_desc = ctk.CTkEntry(row2, placeholder_text="Ex: Supermercado")
        self.ed_tx_desc.pack(side="left", fill="x", expand=True)

        # Campo Valor
        row3 = ctk.CTkFrame(form, fg_color="transparent")
        row3.pack(fill="x", pady=5)
        ctk.CTkLabel(row3, text="Valor (R$)", width=80).pack(side="left", padx=5)
        self.ed_tx_amount = ctk.CTkEntry(row3, placeholder_text="Ex: -100,00")
        self.ed_tx_amount.pack(side="left", fill="x", expand=True)

        # Campo Conta
        row4 = ctk.CTkFrame(form, fg_color="transparent")
        row4.pack(fill="x", pady=5)
        ctk.CTkLabel(row4, text="Conta", width=80).pack(side="left", padx=5)
        self.cmb_tx_account = ctk.CTkOptionMenu(row4, values=list(self.account_map.keys()) or ["Nenhuma conta"])
        self.cmb_tx_account.pack(side="left", fill="x", expand=True)

        # Campo Categoria
        row5 = ctk.CTkFrame(form, fg_color="transparent")
        row5.pack(fill="x", pady=5)
        ctk.CTkLabel(row5, text="Categoria", width=80).pack(side="left", padx=5)
        self.cmb_tx_category = ctk.CTkOptionMenu(row5, values=[""] + list(self.category_map.keys()))
        self.cmb_tx_category.pack(side="left", fill="x", expand=True)

        # Campo Prioridade (NOVO)
        row_prio = ctk.CTkFrame(form, fg_color="transparent")
        row_prio.pack(fill="x", pady=5)
        ctk.CTkLabel(row_prio, text="Prioridade", width=80).pack(side="left", padx=5)
        self.cmb_tx_prio = ctk.CTkOptionMenu(row_prio, values=[""] + list(self.exp_types_map.keys()))
        self.cmb_tx_prio.pack(side="left", fill="x", expand=True)

        # Campo Parcelas
        row6 = ctk.CTkFrame(form, fg_color="transparent")
        row6.pack(fill="x", pady=5)
        ctk.CTkLabel(row6, text="Nº Parcelas", width=80).pack(side="left", padx=5)
        self.ed_tx_installments = ctk.CTkEntry(row6, placeholder_text="1")
        self.ed_tx_installments.insert(0, "1")
        self.ed_tx_installments.pack(side="left", fill="x", expand=True)

        # Botões
        btn_frame = ctk.CTkFrame(form, fg_color="transparent")
        btn_frame.pack(fill="x", pady=20)
        self.btn_tx_delete = ctk.CTkButton(btn_frame, text="Excluir", fg_color=COLOR_EXPENSE, hover_color="#C0392B",
                                           command=self.delete_transaction)
        self.btn_tx_save = ctk.CTkButton(btn_frame, text="Salvar", command=self.save_transaction)
        self.btn_tx_save.pack(side="right", padx=5)

        if tx_id:
            self.editor_window.title("Editar Transação")
            tx = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            if not tx:
                messagebox.showerror("Erro", "Transação não encontrada.")
                conn.close()
                self.editor_window.destroy()
                return

            date_str = datetime.strptime(tx['posted_date'], '%Y-%m-%d').strftime('%d/%m/%Y')
            self.ed_tx_date.insert(0, date_str)
            self.ed_tx_desc.insert(0, tx['description'])
            self.ed_tx_amount.insert(0, str(tx['amount']).replace(".", ","))

            if tx['account_id'] in self.account_map_inv:
                self.cmb_tx_account.set(self.account_map_inv[tx['account_id']])
            if tx['category_id'] and tx['category_id'] in self.category_map_inv:
                self.cmb_tx_category.set(self.category_map_inv[tx['category_id']])
            else:
                self.cmb_tx_category.set("")

            # Setar Prioridade se existir
            if tx['expense_type_id'] and tx['expense_type_id'] in self.exp_types_map_inv:
                self.cmb_tx_prio.set(self.exp_types_map_inv[tx['expense_type_id']])
            else:
                self.cmb_tx_prio.set("")

            self.btn_tx_delete.pack(side="left", padx=5)
            self.ed_tx_installments.configure(state="disabled", placeholder_text="Não é possível editar parcelas")
        else:
            self.editor_window.title("Adicionar Transação")
            self.ed_tx_date.insert(0, date.today().strftime('%d/%m/%Y'))

        conn.close()

    def save_transaction(self):
        try:
            posted_date_str = self.ed_tx_date.get()
            posted_date = parse_date_any(posted_date_str, default_to_today=True)
            description = self.ed_tx_desc.get().strip()
            amount_total = norm_decimal_br_to_float(self.ed_tx_amount.get())
            account_name = self.cmb_tx_account.get()
            category_name = self.cmb_tx_category.get()
            prio_name = self.cmb_tx_prio.get()  # Novo
            num_installments = to_int_safe(self.ed_tx_installments.get(), 1)

            if not description or amount_total == 0.0 or account_name == "Nenhuma conta":
                messagebox.showwarning("Atenção", "Preencha Data, Descrição, Valor e Conta.",
                                       parent=self.editor_window)
                return

            account_id = self.account_map.get(account_name)
            category_id = self.category_map.get(category_name)
            expense_type_id = self.exp_types_map.get(prio_name)  # Novo ID

            conn = get_conn()

            if self.editor_tx_id:
                # --- Modo Edição (Simples) ---
                conn.execute("""
                    UPDATE transactions 
                    SET posted_date=?, description=?, amount=?, account_id=?, category_id=?, expense_type_id=?
                    WHERE id = ?
                """, (posted_date, description, amount_total, account_id, category_id, expense_type_id,
                      self.editor_tx_id))
            else:
                # --- Modo Criação (Com Parcelas) ---
                if num_installments is None or num_installments <= 0:
                    num_installments = 1

                amount_per_installment = round(amount_total / num_installments, 2)

                # Se for despesa, garante sinal negativo se o usuário não digitou
                # (Opcional, dependendo da sua lógica de importação, mas bom padronizar)
                # Aqui mantemos o valor que o usuário digitou.

                desc_parcela_1 = f"{description} (1/{num_installments})" if num_installments > 1 else description
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO transactions (posted_date, description, amount, account_id, category_id, expense_type_id, raw_type, Usuario)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (posted_date, desc_parcela_1, amount_per_installment, account_id, category_id, expense_type_id,
                      "MANUAL",
                      self.username))

                base_tx_id = cur.lastrowid

                if num_installments > 1:
                    base_date = datetime.strptime(posted_date, '%Y-%m-%d').date()
                    for i in range(1, num_installments):
                        parcela_num = i + 1
                        due_date = add_months(base_date, i)
                        desc_parcela_n = f"{description} ({parcela_num}/{num_installments})"

                        conn.execute("""
                            INSERT INTO installments (base_transaction_id, account_id, description, category_id, due_date, amount, current_installment, total_installments, Usuario)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (base_tx_id, account_id, desc_parcela_n, category_id, due_date.isoformat(),
                              amount_per_installment, parcela_num, num_installments, self.username))

            conn.commit()
            conn.close()
            self.editor_window.destroy()
            self.editor_window = None
            self.refresh_all()
        except Exception as e:
            messagebox.showerror("Erro ao Salvar", f"Ocorreu um erro: {e}", parent=self.editor_window)
            if conn: conn.close()

    def delete_transaction(self):
        if not self.editor_tx_id: return
        if messagebox.askyesno("Confirmar",
                               "Tem certeza que deseja excluir esta transação?\n(Se for uma parcela, isso excluirá TODAS as parcelas futuras.)",
                               parent=self.editor_window):
            try:
                conn = get_conn()
                conn.execute("DELETE FROM installments WHERE base_transaction_id = ?", (self.editor_tx_id,))
                conn.execute("DELETE FROM transactions WHERE id = ?", (self.editor_tx_id,))
                conn.commit()
                conn.close()
                self.editor_window.destroy()
                self.editor_window = None
                self.refresh_all()
            except Exception as e:
                messagebox.showerror("Erro ao Excluir", f"Ocorreu um erro: {e}", parent=self.editor_window)

    # ===== Contas =====
    def build_accounts(self):
        tab = self.tabs["Contas"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")

        title = ctk.CTkLabel(top_frame, text="Minhas Contas",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(side="left", anchor="w")
        ctk.CTkButton(top_frame, text="Ajustar Saldo", command=self.open_balance_adjuster, fg_color=COLOR_NEUTRAL,
                      hover_color="#2980B9").pack(side="right", padx=10)
        ctk.CTkButton(top_frame, text="Adicionar Conta", command=self.open_account_editor).pack(side="right")
        ctk.CTkButton(top_frame, text="Recarregar", command=self.refresh_accounts, fg_color="transparent",
                      border_width=1).pack(side="right", padx=(0, 10))

        self.acc_scroll_frame = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        self.acc_scroll_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

    def refresh_accounts(self):
        for w in self.acc_scroll_frame.winfo_children():
            w.destroy()
        accounts = get_accounts_with_balance_cached(usuario=self.username)
        if not accounts:
            ctk.CTkLabel(self.acc_scroll_frame, text="Nenhuma conta cadastrada.").pack(padx=10, pady=10)
            return
        for acc in accounts:
            self.create_account_row(self.acc_scroll_frame, acc)

    def create_account_row(self, master, acc):
        acc_id = acc['id']
        row_frame = ctk.CTkFrame(master)
        row_frame.pack(fill="x", padx=5, pady=4)
        row_frame.grid_columnconfigure(2, weight=1)
        ctk.CTkLabel(row_frame, text=f"ID: {acc_id}", width=50).grid(row=0, column=0, padx=10, pady=8, sticky="w")
        ctk.CTkLabel(row_frame, text=acc['name'], font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=1,
                                                                                                 padx=10, pady=8,
                                                                                                 sticky="w")
        details = f"{acc['type']} | {acc['institution'] or 'N/A'}"
        if acc['type'] == 'cartão_credito':
            details += f" | Limite: {format_brl(acc['card_limit'])}"
        ctk.CTkLabel(row_frame, text=details, font=ctk.CTkFont(size=12), text_color="gray").grid(row=0, column=2,
                                                                                                 padx=10, pady=8,
                                                                                                 sticky="w")
        saldo_val = acc['Saldo']
        saldo_color = COLOR_INCOME if saldo_val >= 0 else COLOR_EXPENSE
        if acc['type'] == 'cartão_credito':
            saldo_color = COLOR_WARN if saldo_val != 0 else "gray"
        ctk.CTkLabel(row_frame, text=format_brl(saldo_val), width=120, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=saldo_color).grid(row=0, column=3, padx=10, pady=8, sticky="e")
        ctk.CTkButton(
            row_frame, text="Editar", width=60,
            command=lambda acc_id=acc_id: self.open_account_editor(acc_id)
        ).grid(row=0, column=4, padx=10, pady=5)

    def open_account_editor(self, acc_id=None):
        if self.account_editor_window is not None and self.account_editor_window.winfo_exists():
            self.account_editor_window.focus()
            return

        self.account_editor_window = ctk.CTkToplevel(self)
        self.account_editor_window.attributes("-topmost", True)
        self.account_editor_window.transient(self)
        self.account_editor_window.geometry("600x700")  # Aumentado para novos campos

        self.editor_acc_id = acc_id
        conn = get_conn()

        form = ctk.CTkFrame(self.account_editor_window, fg_color="transparent")
        form.pack(padx=20, pady=20, fill="both", expand=True)
        form.columnconfigure(1, weight=1)

        # Campos básicos
        ctk.CTkLabel(form, text="Nome da Conta", width=120).grid(row=0, column=0, padx=5, pady=8, sticky="w")
        self.ed_acc_name = ctk.CTkEntry(form, placeholder_text="Ex: NuConta, Cartão XP, Tesouro Direto")
        self.ed_acc_name.grid(row=0, column=1, columnspan=2, padx=5, pady=8, sticky="ew")

        ctk.CTkLabel(form, text="Instituição", width=120).grid(row=1, column=0, padx=5, pady=8, sticky="w")
        self.ed_acc_inst = ctk.CTkEntry(form, placeholder_text="Ex: Nubank, Banco do Brasil, XP Investimentos")
        self.ed_acc_inst.grid(row=1, column=1, columnspan=2, padx=5, pady=8, sticky="ew")

        ctk.CTkLabel(form, text="Tipo da Conta", width=120).grid(row=2, column=0, padx=5, pady=8, sticky="w")
        self.cmb_acc_type = ctk.CTkOptionMenu(form,
                                              values=['corrente', 'poupança', 'cartão_credito', 'outro', 'investimento',
                                                      'investimento_automatico'],
                                              command=self.toggle_account_fields)
        self.cmb_acc_type.grid(row=2, column=1, columnspan=2, padx=5, pady=8, sticky="ew")

        ctk.CTkLabel(form, text="Saldo Inicial (R$)", width=120).grid(row=3, column=0, padx=5, pady=8, sticky="w")
        self.ed_acc_balance = ctk.CTkEntry(form, placeholder_text="0,00 (Usado apenas na criação)")
        self.ed_acc_balance.grid(row=3, column=1, columnspan=2, padx=5, pady=8, sticky="ew")

        # Frame para campos específicos por tipo
        self.specific_fields_frame = ctk.CTkFrame(form, fg_color="transparent")
        self.specific_fields_frame.grid(row=4, column=0, columnspan=3, sticky="ew", pady=10)
        self.specific_fields_frame.columnconfigure(1, weight=1)

        # Frame para cartão de crédito
        self.card_frame = ctk.CTkFrame(self.specific_fields_frame, fg_color="transparent")
        self.card_frame.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.card_frame.columnconfigure((0, 1), weight=1)

        # Frame para conta corrente (cheque especial)
        self.current_frame = ctk.CTkFrame(self.specific_fields_frame, fg_color="transparent")
        self.current_frame.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.current_frame.columnconfigure((0, 1), weight=1)

        # Frame para investimento
        self.investment_frame = ctk.CTkFrame(self.specific_fields_frame, fg_color="transparent")
        self.investment_frame.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.investment_frame.columnconfigure((0, 1), weight=1)

        # Frame para investimento automático
        self.auto_investment_frame = ctk.CTkFrame(self.specific_fields_frame, fg_color="transparent")
        self.auto_investment_frame.grid(row=3, column=0, columnspan=2, sticky="ew")
        self.auto_investment_frame.columnconfigure((0, 1), weight=1)

        btn_frame = ctk.CTkFrame(form, fg_color="transparent")
        btn_frame.grid(row=5, column=0, columnspan=3, pady=20, sticky="ew")
        self.btn_acc_delete = ctk.CTkButton(btn_frame, text="Excluir", fg_color=COLOR_EXPENSE, hover_color="#C0392B",
                                            command=self.delete_account)
        self.btn_acc_save = ctk.CTkButton(btn_frame, text="Salvar", command=self.save_account)
        self.btn_acc_save.pack(side="right", padx=5)

        if acc_id:
            self.account_editor_window.title("Editar Conta")
            acc = get_account_details(acc_id, conn)
            if not acc:
                messagebox.showerror("Erro", "Conta não encontrada.")
                conn.close()
                self.account_editor_window.destroy()
                return
            self.ed_acc_name.insert(0, acc['name'])
            self.ed_acc_inst.insert(0, acc['institution'] or "")
            self.cmb_acc_type.set(acc['type'])
            self.ed_acc_balance.insert(0, str(acc['opening_balance']).replace(".", ","))
            self.ed_acc_balance.configure(state="disabled", text_color="gray")

            # Preenche campos específicos
            if acc['type'] == 'cartão_credito':
                self.ed_acc_limit.insert(0, str(acc['card_limit'] or "0,00").replace(".", ","))
                self.ed_acc_close.insert(0, str(acc['invoice_close_day'] or ""))
                self.ed_acc_due.insert(0, str(acc['invoice_due_day'] or ""))
            elif acc['type'] == 'corrente':
                self.ed_overdraft_limit.insert(0, str(acc['overdraft_limit'] or "0,00").replace(".", ","))
                self.ed_overdraft_rate.insert(0, str(acc['overdraft_rate'] or "0,00").replace(".", ","))
            elif acc['type'] == 'investimento':
                self.ed_inv_rate_annual.insert(0, str(acc['investment_rate_annual'] or "0,00").replace(".", ","))
                self.ed_inv_rate_monthly.insert(0, str(acc['investment_rate_monthly'] or "0,00").replace(".", ","))
            elif acc['type'] == 'investimento_automatico':
                self.ed_auto_inv_rate_annual.insert(0, str(acc['investment_rate_annual'] or "0,00").replace(".", ","))
                self.ed_auto_inv_rate_monthly.insert(0, str(acc['investment_rate_monthly'] or "0,00").replace(".", ","))
                # Preenche conta vinculada
                if acc['linked_account_id']:
                    linked_acc = get_account_details(acc['linked_account_id'], conn)
                    if linked_acc:
                        self.cmb_linked_account.set(linked_acc['name'])

            self.btn_acc_delete.pack(side="left", padx=5)
        else:
            self.account_editor_window.title("Adicionar Conta")
            self.cmb_acc_type.set("corrente")

        self.toggle_account_fields(self.cmb_acc_type.get())
        conn.close()

    def toggle_account_fields(self, selected_type):
        """Mostra/oculta campos específicos baseados no tipo de conta"""
        # Limpa todos os frames primeiro
        for frame in [self.card_frame, self.current_frame, self.investment_frame, self.auto_investment_frame]:
            for widget in frame.winfo_children():
                widget.destroy()

        # Oculta todos os frames
        self.card_frame.grid_remove()
        self.current_frame.grid_remove()
        self.investment_frame.grid_remove()
        self.auto_investment_frame.grid_remove()

        if selected_type == 'cartão_credito':
            self.card_frame.grid()
            self.card_frame.columnconfigure((0, 1), weight=1)

            # Limite
            self.lbl_acc_limit = ctk.CTkLabel(self.card_frame, text="Limite (R$)", width=120)
            self.lbl_acc_limit.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_acc_limit = ctk.CTkEntry(self.card_frame, placeholder_text="5000,00")
            self.ed_acc_limit.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            # Tipo de fechamento
            self.lbl_close_type = ctk.CTkLabel(self.card_frame, text="Tipo Fechamento", width=120)
            self.lbl_close_type.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.cmb_close_type = ctk.CTkOptionMenu(self.card_frame,
                                                    values=["Dia Fixo", "Data Variável"],
                                                    command=self.toggle_close_type)
            self.cmb_close_type.grid(row=1, column=1, padx=5, pady=8, sticky="ew")
            self.cmb_close_type.set("Dia Fixo")

            # Frame para dia fixo
            self.fixed_day_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
            self.fixed_day_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
            self.fixed_day_frame.grid_columnconfigure((0, 1), weight=1)

            self.lbl_acc_close = ctk.CTkLabel(self.fixed_day_frame, text="Dia Fechamento", width=120)
            self.lbl_acc_close.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_acc_close = ctk.CTkEntry(self.fixed_day_frame, placeholder_text="Ex: 20 (dia do mês)")
            self.ed_acc_close.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            self.lbl_acc_due = ctk.CTkLabel(self.fixed_day_frame, text="Dia Vencimento", width=120)
            self.lbl_acc_due.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.ed_acc_due = ctk.CTkEntry(self.fixed_day_frame, placeholder_text="Ex: 28 (dia do mês)")
            self.ed_acc_due.grid(row=1, column=1, padx=5, pady=8, sticky="ew")

            # Frame para data variável
            self.variable_date_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
            self.variable_date_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
            self.variable_date_frame.grid_columnconfigure((0, 1), weight=1)

            self.lbl_variable_info = ctk.CTkLabel(self.variable_date_frame,
                                                  text="Para data variável, o sistema usará a data de\nfechamento detectada no PDF de cada fatura.",
                                                  font=ctk.CTkFont(size=11),
                                                  text_color=COLOR_NEUTRAL)
            self.lbl_variable_info.grid(row=0, column=0, columnspan=2, padx=5, pady=8, sticky="w")

            self.variable_date_frame.grid_remove()

        elif selected_type == 'corrente':
            self.current_frame.grid()
            self.current_frame.columnconfigure((0, 1), weight=1)

            # Cheque especial
            self.lbl_overdraft_limit = ctk.CTkLabel(self.current_frame, text="Limite Cheque Especial (R$)", width=120)
            self.lbl_overdraft_limit.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_overdraft_limit = ctk.CTkEntry(self.current_frame, placeholder_text="1000,00")
            self.ed_overdraft_limit.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            self.lbl_overdraft_rate = ctk.CTkLabel(self.current_frame, text="Taxa Juros Mensal (%)", width=120)
            self.lbl_overdraft_rate.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.ed_overdraft_rate = ctk.CTkEntry(self.current_frame, placeholder_text="Ex: 8,5")
            self.ed_overdraft_rate.grid(row=1, column=1, padx=5, pady=8, sticky="ew")

        elif selected_type == 'investimento':
            self.investment_frame.grid()
            self.investment_frame.columnconfigure((0, 1), weight=1)

            self.lbl_inv_rate_annual = ctk.CTkLabel(self.investment_frame, text="Rendimento Anual (%)", width=120)
            self.lbl_inv_rate_annual.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_inv_rate_annual = ctk.CTkEntry(self.investment_frame, placeholder_text="Ex: 12,5")
            self.ed_inv_rate_annual.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            self.lbl_inv_rate_monthly = ctk.CTkLabel(self.investment_frame, text="Rendimento Mensal (%)", width=120)
            self.lbl_inv_rate_monthly.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.ed_inv_rate_monthly = ctk.CTkEntry(self.investment_frame, placeholder_text="Ex: 1,0")
            self.ed_inv_rate_monthly.grid(row=1, column=1, padx=5, pady=8, sticky="ew")

        elif selected_type == 'investimento_automatico':
            self.auto_investment_frame.grid()
            self.auto_investment_frame.columnconfigure((0, 1), weight=1)

            # Taxas de rendimento
            self.lbl_auto_inv_rate_annual = ctk.CTkLabel(self.auto_investment_frame, text="Rendimento Anual (%)",
                                                         width=120)
            self.lbl_auto_inv_rate_annual.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_auto_inv_rate_annual = ctk.CTkEntry(self.auto_investment_frame, placeholder_text="Ex: 12,5")
            self.ed_auto_inv_rate_annual.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            self.lbl_auto_inv_rate_monthly = ctk.CTkLabel(self.auto_investment_frame, text="Rendimento Mensal (%)",
                                                          width=120)
            self.lbl_auto_inv_rate_monthly.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.ed_auto_inv_rate_monthly = ctk.CTkEntry(self.auto_investment_frame, placeholder_text="Ex: 1,0")
            self.ed_auto_inv_rate_monthly.grid(row=1, column=1, padx=5, pady=8, sticky="ew")

            # Conta vinculada
            self.lbl_linked_account = ctk.CTkLabel(self.auto_investment_frame, text="Conta Corrente Vinculada",
                                                   width=120)
            self.lbl_linked_account.grid(row=2, column=0, padx=5, pady=8, sticky="w")

            conn = get_conn()
            current_accounts = conn.execute(
                "SELECT name FROM accounts WHERE type = 'corrente' AND Usuario = ?",
                (self.username,)
            ).fetchall()
            conn.close()

            account_names = [acc['name'] for acc in current_accounts]
            self.cmb_linked_account = ctk.CTkOptionMenu(
                self.auto_investment_frame,
                values=account_names or ["Nenhuma conta corrente"]
            )
            self.cmb_linked_account.grid(row=2, column=1, padx=5, pady=8, sticky="ew")

    def toggle_card_fields(self, selected_type):
        if selected_type == 'cartão_credito':
            # Limpar frame primeiro
            for widget in self.card_frame.winfo_children():
                widget.destroy()

            self.card_frame.grid_columnconfigure((0, 1), weight=1)

            # Limite
            self.lbl_acc_limit = ctk.CTkLabel(self.card_frame, text="Limite (R$)", width=120)
            self.lbl_acc_limit.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_acc_limit = ctk.CTkEntry(self.card_frame, placeholder_text="5000,00")
            self.ed_acc_limit.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            # Tipo de fechamento
            self.lbl_close_type = ctk.CTkLabel(self.card_frame, text="Tipo Fechamento", width=120)
            self.lbl_close_type.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.cmb_close_type = ctk.CTkOptionMenu(self.card_frame,
                                                    values=["Dia Fixo", "Data Variável"],
                                                    command=self.toggle_close_type)
            self.cmb_close_type.grid(row=1, column=1, padx=5, pady=8, sticky="ew")
            self.cmb_close_type.set("Dia Fixo")

            # Frame para dia fixo
            self.fixed_day_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
            self.fixed_day_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
            self.fixed_day_frame.grid_columnconfigure((0, 1), weight=1)

            self.lbl_acc_close = ctk.CTkLabel(self.fixed_day_frame, text="Dia Fechamento", width=120)
            self.lbl_acc_close.grid(row=0, column=0, padx=5, pady=8, sticky="w")
            self.ed_acc_close = ctk.CTkEntry(self.fixed_day_frame, placeholder_text="Ex: 20 (dia do mês)")
            self.ed_acc_close.grid(row=0, column=1, padx=5, pady=8, sticky="ew")

            self.lbl_acc_due = ctk.CTkLabel(self.fixed_day_frame, text="Dia Vencimento", width=120)
            self.lbl_acc_due.grid(row=1, column=0, padx=5, pady=8, sticky="w")
            self.ed_acc_due = ctk.CTkEntry(self.fixed_day_frame, placeholder_text="Ex: 28 (dia do mês)")
            self.ed_acc_due.grid(row=1, column=1, padx=5, pady=8, sticky="ew")

            # Frame para data variável (inicialmente escondido)
            self.variable_date_frame = ctk.CTkFrame(self.card_frame, fg_color="transparent")
            self.variable_date_frame.grid(row=2, column=0, columnspan=2, sticky="ew", padx=5, pady=5)
            self.variable_date_frame.grid_columnconfigure((0, 1), weight=1)

            self.lbl_variable_info = ctk.CTkLabel(self.variable_date_frame,
                                                  text="Para data variável, o sistema usará a data de\nfechamento detectada no PDF de cada fatura.",
                                                  font=ctk.CTkFont(size=11),
                                                  text_color=COLOR_NEUTRAL)
            self.lbl_variable_info.grid(row=0, column=0, columnspan=2, padx=5, pady=8, sticky="w")

            # Inicialmente mostrar apenas o frame de dia fixo
            self.variable_date_frame.grid_remove()

        else:
            for widget in self.card_frame.winfo_children():
                widget.destroy()

    def toggle_close_type(self, selected_type):
        """Alterna entre dia fixo e data variável"""
        if selected_type == "Dia Fixo":
            self.fixed_day_frame.grid()
            self.variable_date_frame.grid_remove()
        else:  # "Data Variável"
            self.fixed_day_frame.grid_remove()
            self.variable_date_frame.grid()

    def save_account(self):
        try:
            name = self.ed_acc_name.get().strip()
            institution = self.ed_acc_inst.get().strip() or None
            acc_type = self.cmb_acc_type.get()

            if not name:
                messagebox.showwarning("Atenção", "O nome da conta é obrigatório.", parent=self.account_editor_window)
                return

            # Inicializa campos específicos
            card_limit = 0.0
            close_day = None
            due_day = None
            close_type = "fixed"
            overdraft_limit = 0.0
            overdraft_rate = 0.0
            investment_rate_annual = 0.0
            investment_rate_monthly = 0.0
            linked_account_id = None

            # Preenche campos baseados no tipo
            if acc_type == 'cartão_credito':
                card_limit = norm_decimal_br_to_float(self.ed_acc_limit.get())
                close_type = "fixed" if self.cmb_close_type.get() == "Dia Fixo" else "variable"

                if close_type == "fixed":
                    close_day = to_int_safe(self.ed_acc_close.get().strip())
                    due_day = to_int_safe(self.ed_acc_due.get().strip())
                    if not (close_day and due_day and card_limit > 0):
                        messagebox.showwarning("Atenção",
                                               "Para cartão com dia fixo, preencha Limite, Dia de Fechamento e Dia de Vencimento.",
                                               parent=self.account_editor_window)
                        return

            elif acc_type == 'corrente':
                overdraft_limit = norm_decimal_br_to_float(self.ed_overdraft_limit.get())
                overdraft_rate = norm_decimal_br_to_float(self.ed_overdraft_rate.get())

            elif acc_type == 'investimento':
                investment_rate_annual = norm_decimal_br_to_float(self.ed_inv_rate_annual.get())
                investment_rate_monthly = norm_decimal_br_to_float(self.ed_inv_rate_monthly.get())

            elif acc_type == 'investimento_automatico':
                investment_rate_annual = norm_decimal_br_to_float(self.ed_auto_inv_rate_annual.get())
                investment_rate_monthly = norm_decimal_br_to_float(self.ed_auto_inv_rate_monthly.get())

                # Obtém ID da conta vinculada
                linked_account_name = self.cmb_linked_account.get()
                if linked_account_name != "Nenhuma conta corrente":
                    conn_check = get_conn()
                    linked_acc = conn_check.execute(
                        "SELECT id FROM accounts WHERE name = ? AND Usuario = ?",
                        (linked_account_name, self.username)
                    ).fetchone()
                    conn_check.close()
                    linked_account_id = linked_acc['id'] if linked_acc else None

            conn = get_conn()

            if self.editor_acc_id:
                # MODO EDIÇÃO
                existing = conn.execute(
                    "SELECT id FROM accounts WHERE name = ? AND Usuario = ? AND id != ?",
                    (name, self.username, self.editor_acc_id)
                ).fetchone()

                if existing:
                    messagebox.showerror("Erro", "Já existe outra conta com esse nome para este usuário.",
                                         parent=self.account_editor_window)
                    conn.close()
                    return

                conn.execute("""
                    UPDATE accounts 
                    SET name=?, institution=?, type=?, card_limit=?, invoice_close_day=?, invoice_due_day=?,
                        overdraft_limit=?, overdraft_rate=?, investment_rate_annual=?, investment_rate_monthly=?,
                        linked_account_id=?
                    WHERE id = ?
                """, (name, institution, acc_type, card_limit, close_day, due_day,
                      overdraft_limit, overdraft_rate, investment_rate_annual, investment_rate_monthly,
                      linked_account_id, self.editor_acc_id))

                self.log_activity("CONTA_EDITADA", f"Conta editada: {name}",
                                  f"Tipo: {acc_type}, Instituição: {institution}")

            else:
                # MODO CRIAÇÃO
                existing = conn.execute(
                    "SELECT id FROM accounts WHERE name = ? AND Usuario = ?",
                    (name, self.username)
                ).fetchone()

                if existing:
                    messagebox.showerror("Erro", "Já existe uma conta com esse nome para este usuário.",
                                         parent=self.account_editor_window)
                    conn.close()
                    return

                opening_balance = norm_decimal_br_to_float(self.ed_acc_balance.get())
                conn.execute("""
                    INSERT INTO accounts (name, institution, type, opening_balance, card_limit, 
                                        invoice_close_day, invoice_due_day, overdraft_limit, overdraft_rate,
                                        investment_rate_annual, investment_rate_monthly, linked_account_id, Usuario)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (name, institution, acc_type, opening_balance, card_limit, close_day, due_day,
                      overdraft_limit, overdraft_rate, investment_rate_annual, investment_rate_monthly,
                      linked_account_id, self.username))

                close_type_str = "Data Variável" if close_type == "variable" else f"Dia Fixo ({close_day})"
                self.log_activity("CONTA_CRIADA", f"Conta criada: {name}",
                                  f"Tipo: {acc_type}, Instituição: {institution}, Fechamento: {close_type_str}")

            conn.commit()
            conn.close()

            cache_key = f"accounts_with_balance_{self.username}"
            cache_manager.clear(cache_key)

            self.account_editor_window.destroy()
            self.account_editor_window = None
            self.refresh_all()

        except sqlite3.IntegrityError as e:
            messagebox.showerror("Erro ao Salvar", f"Erro de integridade no banco: {e}",
                                 parent=self.account_editor_window)
            if conn: conn.close()
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e):
                messagebox.showerror("Erro de Banco de Dados",
                                     "O banco de dados está temporariamente bloqueado.\n\nTente novamente em alguns segundos.",
                                     parent=self.account_editor_window)
            else:
                messagebox.showerror("Erro de Banco de Dados", f"Erro operacional: {e}",
                                     parent=self.account_editor_window)
            if conn: conn.close()
        except Exception as e:
            messagebox.showerror("Erro ao Salvar", f"Ocorreu um erro: {e}", parent=self.account_editor_window)
            if conn: conn.close()

    def process_auto_investment(self):
        """Processa investimento automático para contas correntes negativas"""
        conn = get_conn()

        try:
            # Encontra todas as contas de investimento automático
            auto_investments = conn.execute("""
                SELECT a1.id as investment_id, a1.name as investment_name, 
                       a1.investment_rate_annual, a1.investment_rate_monthly,
                       a2.id as current_account_id, a2.name as current_account_name,
                       a1.linked_account_id
                FROM accounts a1
                JOIN accounts a2 ON a1.linked_account_id = a2.id
                WHERE a1.type = 'investimento_automatico' 
                AND a1.Usuario = ?
            """, (self.username,)).fetchall()

            today = date.today().isoformat()

            for investment in auto_investments:
                # Calcula saldo da conta corrente
                current_balance_result = conn.execute("""
                    SELECT ROUND(COALESCE(SUM(t.amount), 0) + a.opening_balance, 2) AS Saldo
                    FROM accounts a 
                    LEFT JOIN transactions t ON t.account_id = a.id
                    WHERE a.id = ? AND a.Usuario = ?
                """, (investment['current_account_id'], self.username)).fetchone()

                current_balance = current_balance_result['Saldo'] if current_balance_result else 0.0

                # Calcula saldo do investimento automático
                investment_balance_result = conn.execute("""
                    SELECT ROUND(COALESCE(SUM(t.amount), 0) + a.opening_balance, 2) AS Saldo
                    FROM accounts a 
                    LEFT JOIN transactions t ON t.account_id = a.id
                    WHERE a.id = ? AND a.Usuario = ?
                """, (investment['investment_id'], self.username)).fetchone()

                investment_balance = investment_balance_result['Saldo'] if investment_balance_result else 0.0

                # Se conta corrente está negativa E investimento tem saldo positivo
                if current_balance < 0 and investment_balance > 0:
                    transfer_amount = min(abs(current_balance), investment_balance)

                    if transfer_amount > 0:
                        # Cria transação de saída do investimento
                        conn.execute("""
                            INSERT INTO transactions (account_id, posted_date, amount, description, 
                                                    raw_type, category_id, Usuario)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (investment['investment_id'], today, -transfer_amount,
                              f"Resgate Automático para {investment['current_account_name']}",
                              "AUTO_INVESTMENT",
                              self.get_category_id(conn, 'Transferência'),
                              self.username))

                        # Cria transação de entrada na conta corrente
                        conn.execute("""
                            INSERT INTO transactions (account_id, posted_date, amount, description, 
                                                    raw_type, category_id, Usuario)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                        """, (investment['current_account_id'], today, transfer_amount,
                              f"Resgate Automático de {investment['investment_name']}",
                              "AUTO_INVESTMENT",
                              self.get_category_id(conn, 'Transferência'),
                              self.username))

                        self.log_activity("INVESTIMENTO_AUTOMATICO",
                                          f"Resgate automático: {format_brl(transfer_amount)}",
                                          f"De: {investment['investment_name']} Para: {investment['current_account_name']}")

            conn.commit()

        except Exception as e:
            print(f"Erro no processamento de investimento automático: {e}")
            conn.rollback()
        finally:
            conn.close()

    def get_category_id(self, conn, category_name):
        """Obtém ID da categoria pelo nome"""
        result = conn.execute(
            "SELECT id FROM categories WHERE name = ? AND Usuario = ?",
            (category_name, self.username)
        ).fetchone()
        return result['id'] if result else None

    def delete_account(self):
        if not self.editor_acc_id: return
        if messagebox.askyesno("Confirmar",
                               "Tem certeza que deseja excluir esta conta?\nTODAS AS TRANSAÇÕES desta conta também serão excluídas.",
                               parent=self.account_editor_window):
            try:
                conn = get_conn()
                conn.execute("DELETE FROM accounts WHERE id = ?", (self.editor_acc_id,))
                conn.commit()
                conn.close()
                self.account_editor_window.destroy()
                self.account_editor_window = None
                self.refresh_all()
            except Exception as e:
                messagebox.showerror("Erro ao Excluir", f"Ocorreu um erro: {e}", parent=self.account_editor_window)

    def open_balance_adjuster(self):
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus();
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("Ajustar Saldo da Conta")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)
        self.editor_window.geometry("400x300")

        conn = get_conn()
        accounts_kv = get_all_accounts_kv(conn, self.username)
        self.account_map = accounts_kv
        non_card_accounts = []
        for name, acc_id in accounts_kv.items():
            acc_details = get_account_details(acc_id, conn)
            if acc_details['type'] != 'cartão_credito':
                non_card_accounts.append(name)

        form = ctk.CTkFrame(self.editor_window, fg_color="transparent");
        form.pack(padx=20, pady=20)

        ctk.CTkLabel(form, text="Selecione a conta (não-cartão):").pack(anchor="w", padx=5, pady=(0, 5))
        cmb_acc = ctk.CTkOptionMenu(form, values=non_card_accounts or ["Nenhuma conta"])
        cmb_acc.pack(fill="x", padx=5, pady=5)

        ctk.CTkLabel(form, text="Informe o saldo ATUAL (R$):").pack(anchor="w", padx=5, pady=(10, 5))
        ent_balance = ctk.CTkEntry(form, placeholder_text="Ex: 1250,30")
        ent_balance.pack(fill="x", padx=5, pady=5)

        def apply_adjustment():
            try:
                account_name = cmb_acc.get()
                account_id = self.account_map.get(account_name)
                if not account_id:
                    messagebox.showwarning("Atenção", "Selecione uma conta.", parent=self.editor_window);
                    return

                current_balance = norm_decimal_br_to_float(ent_balance.get())

                conn_apply = get_conn()
                r = conn_apply.execute("""
                    SELECT ROUND(COALESCE(SUM(t.amount), 0) + a.opening_balance, 2) AS Saldo
                    FROM accounts a LEFT JOIN transactions t ON t.account_id = a.id
                    WHERE a.id = ? AND a.Usuario = ?
                """, (account_id, self.username)).fetchone()

                system_balance = r['Saldo'] if r else 0.0
                adjustment_amount = current_balance - system_balance

                if abs(adjustment_amount) < 0.01:
                    messagebox.showinfo("Ajuste de Saldo", "O saldo já está correto.", parent=self.editor_window);
                    self.editor_window.destroy();
                    return

                cat_r = conn_apply.execute(
                    "SELECT id FROM categories WHERE name = 'Ajuste de Saldo' AND (Usuario IS NULL OR Usuario=?)",
                    (self.username,)).fetchone()
                cat_id = cat_r['id'] if cat_r else None

                conn_apply.execute("""
                    INSERT INTO transactions (posted_date, description, amount, account_id, category_id, raw_type, Usuario)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    date.today().isoformat(),
                    f"Ajuste de Saldo (Sistema: {system_balance} -> Atual: {current_balance})",
                    adjustment_amount, account_id, cat_id, "ADJUSTMENT", self.username
                ))
                conn_apply.commit()
                conn_apply.close()

                messagebox.showinfo("Sucesso", f"Ajuste de {format_brl(adjustment_amount)} aplicado.",
                                    parent=self.editor_window)
                self.editor_window.destroy()
                self.refresh_all()

            except Exception as e:
                messagebox.showerror("Erro", f"Falha no ajuste: {e}", parent=self.editor_window)

        ctk.CTkButton(form, text="Aplicar Ajuste", command=apply_adjustment).pack(fill="x", padx=5, pady=20)
        conn.close()

    # ===== Cartões de Crédito (V18.2 - Buscar Competência com Máscara) =====
    def build_credit_cards(self):
        tab = self.tabs["Cartões de Crédito"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")

        title = ctk.CTkLabel(top_frame, text="Meus Cartões de Crédito",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(side="left", anchor="w")
        ctk.CTkButton(top_frame, text="Recarregar", command=self.refresh_credit_cards, fg_color="transparent",
                      border_width=1).pack(side="right")

        self.cc_scroll_frame = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        self.cc_scroll_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.cc_scroll_frame.grid_columnconfigure((0, 1, 2), weight=1)

    def refresh_credit_cards(self):
        for w in self.cc_scroll_frame.winfo_children():
            w.destroy()

        conn = get_conn()
        all_accounts = get_accounts_with_balance_cached(conn, self.username)
        credit_cards = [acc for acc in all_accounts if acc['type'] == 'cartão_credito']

        if not credit_cards:
            ctk.CTkLabel(self.cc_scroll_frame,
                         text="Nenhum cartão de crédito cadastrado.\nVá para a aba 'Contas' e adicione um.").pack(
                padx=10, pady=20)
            conn.close()
            return

        row, col = 0, 0
        for card in credit_cards:
            self.create_credit_card_card(self.cc_scroll_frame, card, row, col, conn)
            col += 1
            if col > 2:
                col = 0
                row += 1

        conn.close()

    def create_credit_card_card(self, master, card, row, col, conn):
        card_frame = ctk.CTkFrame(master, corner_radius=12)
        card_frame.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")
        card_frame.grid_columnconfigure(0, weight=1)

        # Aumentar o tamanho do card
        card_frame.configure(height=340)

        title_frame = ctk.CTkFrame(card_frame, fg_color="transparent")
        title_frame.pack(fill="x", padx=15, pady=(15, 5))
        ctk.CTkLabel(title_frame, text=card['name'], font=ctk.CTkFont(size=18, weight="bold")).pack(side="left",
                                                                                                    anchor="w")
        ctk.CTkLabel(title_frame, text=card['institution'], font=ctk.CTkFont(size=12, weight="normal"),
                     text_color="gray").pack(side="left", padx=10, anchor="w")

        # Mostrar tipo de fechamento
        close_type = "Data Variável" if not card['invoice_close_day'] else f"Dia {card['invoice_close_day']}"
        ctk.CTkLabel(title_frame, text=close_type, font=ctk.CTkFont(size=10),
                     text_color=COLOR_NEUTRAL).pack(side="right", anchor="e")

        limit_frame = ctk.CTkFrame(card_frame, fg_color="transparent")
        limit_frame.pack(fill="x", padx=15, pady=5)
        limit_frame.grid_columnconfigure((0, 1), weight=1)

        # --- Lógica de Saldo V16 ---
        total_parcelas_futuras_raw = get_pending_installments_summary(conn, card['id'], date.today(), self.username)
        total_utilizado = -(card['Saldo'] + total_parcelas_futuras_raw)
        available_limit = card['card_limit'] - total_utilizado
        total_limit = card['card_limit']

        ctk.CTkLabel(limit_frame, text="Disponível", font=ctk.CTkFont(size=12), text_color="gray").grid(row=0, column=0,
                                                                                                        sticky="w")
        ctk.CTkLabel(limit_frame, text="Limite Total", font=ctk.CTkFont(size=12), text_color="gray").grid(row=0,
                                                                                                          column=1,
                                                                                                          sticky="e")

        available_color = COLOR_INCOME if available_limit > total_limit * 0.2 else COLOR_WARN
        if available_limit < 0: available_color = COLOR_EXPENSE

        ctk.CTkLabel(limit_frame, text=format_brl(available_limit), font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=available_color).grid(row=1, column=0, sticky="w")
        ctk.CTkLabel(limit_frame, text=format_brl(total_limit), font=ctk.CTkFont(size=14, weight="bold"),
                     text_color="gray").grid(row=1, column=1, sticky="e")

        progress_limit = 0.0
        if total_limit > 0:
            progress_limit = total_utilizado / total_limit
        progress_color = COLOR_NEUTRAL
        if progress_limit > 0.7: progress_color = COLOR_WARN
        if progress_limit > 0.9: progress_color = COLOR_EXPENSE
        bar = ctk.CTkProgressBar(card_frame, progress_color=progress_color, fg_color="#333333")

        bar.set(progress_limit if 0 < progress_limit < 1 else (1 if progress_limit >= 1 else 0))

        bar.pack(fill="x", padx=15, pady=(5, 10))

        # --- Faturas (SÓ para cartões com dia fixo) ---
        if card['invoice_close_day'] and card['invoice_due_day']:
            dates = get_invoice_dates(card)
            if dates:
                fatura_atual_total = get_invoice_summary(card['id'], dates['current_start'], dates['current_end'], conn,
                                                         self.username)
                fatura_futura_total = get_invoice_summary(card['id'], dates['future_start'], dates['future_end'], conn,
                                                          self.username)

                ctk.CTkLabel(card_frame, text=f"Fatura Atual (Vence {dates['current_due'].strftime('%d/%m')})",
                             font=ctk.CTkFont(size=13, weight="bold")).pack(fill="x", padx=15, pady=(15, 0))
                ctk.CTkButton(card_frame, text=format_brl(fatura_atual_total), font=ctk.CTkFont(size=20, weight="bold"),
                              fg_color=COLOR_WARN,
                              command=lambda c=card, d=dates, t=fatura_atual_total: self.open_invoice_details_modal(
                                  c['id'], c['name'], "Fatura Atual", d['current_start'], d['current_end'], t
                              )).pack(fill="x", padx=15, pady=(5, 10))

                ctk.CTkLabel(card_frame, text=f"Próxima Fatura (Parcial)", font=ctk.CTkFont(size=12),
                             text_color="gray").pack(fill="x", padx=15, pady=(5, 0))
                ctk.CTkButton(card_frame, text=format_brl(fatura_futura_total),
                              font=ctk.CTkFont(size=14, weight="bold"),
                              fg_color="gray",
                              command=lambda c=card, d=dates, t=fatura_futura_total: self.open_invoice_details_modal(
                                  c['id'], c['name'], "Fatura Futura", d['future_start'], d['future_end'], t
                              )).pack(fill="x", padx=15, pady=(5, 15))
        else:
            # Para cartões com data variável
            ctk.CTkLabel(card_frame, text="Cartão com Data Variável",
                         font=ctk.CTkFont(size=13, weight="bold")).pack(fill="x", padx=15, pady=(15, 0))
            ctk.CTkLabel(card_frame, text="Use a busca por competência",
                         font=ctk.CTkFont(size=11), text_color="gray").pack(fill="x", padx=15, pady=(0, 10))

        # --- Buscar Competência (funciona para ambos os tipos) ---
        search_frame = ctk.CTkFrame(card_frame, fg_color="transparent")
        search_frame.pack(fill="x", padx=15, pady=(10, 15))

        ctk.CTkLabel(search_frame, text="Buscar Competência:", font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 5))

        # Criar uma variável específica para este entry
        ed_search_month = ctk.CTkEntry(search_frame, placeholder_text="MM/AAAA", width=80)
        ed_search_month.pack(side="left", padx=(0, 5))

        # Função local para formatar este entry específico
        def format_this_entry(event=None):
            text = ed_search_month.get().replace("/", "")
            if len(text) > 6:
                text = text[:6]
            if len(text) > 2:
                text = f"{text[:2]}/{text[2:]}"
            ed_search_month.delete(0, "end")
            ed_search_month.insert(0, text)

        ed_search_month.bind("<KeyRelease>", lambda e: format_this_entry())

        # Função local para buscar com este entry específico
        def search_with_this_entry():
            month_year_str = ed_search_month.get().strip()
            if not month_year_str:
                messagebox.showwarning("Atenção", "Informe a competência no formato MM/AAAA")
                return

            try:
                # Converter MM/AAAA para AAAA-MM
                month, year = month_year_str.split('/')
                target_date = date(int(year), int(month), 15)  # Dia 15 como referência

                # Para cartões com data variável, usar período fixo do mês
                if not card['invoice_close_day']:
                    # Para data variável, assumir período do mês inteiro
                    start_date = target_date.replace(day=1)
                    if target_date.month == 12:
                        end_date = target_date.replace(year=target_date.year + 1, month=1, day=1) - timedelta(days=1)
                    else:
                        end_date = target_date.replace(month=target_date.month + 1, day=1) - timedelta(days=1)

                    conn = get_conn()
                    fatura_total = get_invoice_summary(card['id'], start_date, end_date, conn, self.username)
                    conn.close()

                    self.open_invoice_details_modal(
                        card['id'], card['name'],
                        f"Fatura {month_year_str}",
                        start_date, end_date,
                        fatura_total
                    )
                else:
                    # Para cartões com dia fixo, usar a lógica normal
                    dates = get_invoice_dates(card, target_date)
                    if not dates:
                        messagebox.showerror("Erro", "Cartão não configurado com dias de fechamento/vencimento")
                        return

                    conn = get_conn()
                    fatura_total = get_invoice_summary(card['id'], dates['current_start'], dates['current_end'], conn,
                                                       self.username)
                    conn.close()

                    self.open_invoice_details_modal(
                        card['id'], card['name'],
                        f"Fatura {month_year_str}",
                        dates['current_start'], dates['current_end'],
                        fatura_total
                    )

            except ValueError:
                messagebox.showerror("Erro", "Formato inválido. Use MM/AAAA (ex: 11/2025)")
            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao buscar fatura: {e}")

        ctk.CTkButton(search_frame, text="Buscar", width=60,
                      command=search_with_this_entry).pack(side="left")

    def format_month_year(self, event):
        """Aplica máscara MM/AAAA no campo de competência"""
        text = self.ed_search_month.get().replace("/", "")
        if len(text) > 6:
            text = text[:6]
        if len(text) > 2:
            text = f"{text[:2]}/{text[2:]}"
        self.ed_search_month.delete(0, "end")
        self.ed_search_month.insert(0, text)

    def format_date_entry(self, entry_widget):
        """Formata campo de data enquanto digita - MÉTODO DA CLASSE"""
        text = entry_widget.get().replace("/", "").replace("-", "").replace(".", "")
        if len(text) > 8:
            text = text[:8]

        if len(text) > 4:
            text = f"{text[:2]}/{text[2:4]}/{text[4:]}"
        elif len(text) > 2:
            text = f"{text[:2]}/{text[2:]}"

        # Remover texto atual e inserir formatado
        entry_widget.delete(0, "end")
        entry_widget.insert(0, text)

    def search_invoice_by_month(self, card):
        """V18.2: Busca fatura por competência específica"""
        month_year_str = self.ed_search_month.get().strip()
        if not month_year_str:
            messagebox.showwarning("Atenção", "Informe a competência no formato MM/AAAA")
            return

        try:
            # Converter MM/AAAA para AAAA-MM
            month, year = month_year_str.split('/')
            target_date = date(int(year), int(month), 15)  # Dia 15 como referência

            dates = get_invoice_dates(card, target_date)
            if not dates:
                messagebox.showerror("Erro", "Cartão não configurado com dias de fechamento/vencimento")
                return

            conn = get_conn()
            fatura_total = get_invoice_summary(card['id'], dates['current_start'], dates['current_end'], conn,
                                               self.username)
            conn.close()

            self.open_invoice_details_modal(
                card['id'], card['name'],
                f"Fatura {month_year_str}",
                dates['current_start'], dates['current_end'],
                fatura_total
            )

        except ValueError:
            messagebox.showerror("Erro", "Formato inválido. Use MM/AAAA (ex: 11/2025)")
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao buscar fatura: {e}")

    def open_invoice_details_modal(self, account_id, account_name, title_prefix, start_date, end_date, total_amount):
        """Modal para mostrar detalhes da fatura"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title(f"{title_prefix} - {account_name}")
        self.editor_window.geometry("800x600")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)

        conn = get_conn()
        transactions = get_transactions_by_date_range(conn, account_id, start_date, end_date, self.username)
        installments = get_installments_details_for_period(conn, account_id, start_date, end_date, self.username)
        conn.close()

        header = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        header.pack(fill="x", padx=15, pady=10)

        date_range_str = f"{start_date.strftime('%d/%m/%Y')} a {end_date.strftime('%d/%m/%Y')}"
        ctk.CTkLabel(header, text=date_range_str, font=ctk.CTkFont(size=14), text_color="gray").pack(side="left")

        ctk.CTkLabel(header, text=format_brl(total_amount), font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=COLOR_WARN).pack(side="right")

        scroll_frame = ctk.CTkScrollableFrame(self.editor_window)
        scroll_frame.pack(fill="both", expand=True, padx=10, pady=10)

        if not transactions and not installments:
            ctk.CTkLabel(scroll_frame, text="Nenhuma transação neste período.").pack(padx=10, pady=20)
            return

        all_entries = []
        for tx in transactions:
            all_entries.append({
                'date': tx['posted_date'],
                'desc': tx['description'],
                'amount': tx['amount'],
                'type': 'transaction'
            })
        for inst in installments:
            all_entries.append({
                'date': inst['due_date'],
                'desc': inst['description'],
                'amount': inst['amount'],
                'type': 'installment'
            })

        all_entries.sort(key=lambda x: x['date'], reverse=True)

        for entry in all_entries:
            row_frame = ctk.CTkFrame(scroll_frame)
            row_frame.pack(fill="x", padx=5, pady=4)
            row_frame.grid_columnconfigure(1, weight=1)

            date_str = datetime.strptime(entry['date'], '%Y-%m-%d').strftime('%d/%m/%Y')
            ctk.CTkLabel(row_frame, text=date_str, width=100, font=ctk.CTkFont(size=12), text_color="gray").grid(row=0,
                                                                                                                 column=0,
                                                                                                                 padx=10,
                                                                                                                 pady=8,
                                                                                                                 sticky="w")

            desc_text = entry['desc']
            if entry['type'] == 'installment':
                desc_text = "📅 " + desc_text  # Emoji para parcelas

            ctk.CTkLabel(row_frame, text=desc_text, font=ctk.CTkFont(size=14)).grid(row=0, column=1, padx=10,
                                                                                    pady=8, sticky="w")

            amount_str = format_brl(entry['amount'])
            amount_color = COLOR_INCOME if entry['amount'] >= 0 else COLOR_EXPENSE
            ctk.CTkLabel(row_frame, text=amount_str, width=100, font=ctk.CTkFont(size=14, weight="bold"),
                         text_color=amount_color).grid(row=0, column=2, padx=10, pady=8, sticky="e")

    # ===== Contas a Vencer =====
    def build_due_bills(self):
        tab = self.tabs["Contas a Vencer"]
        for w in tab.winfo_children(): w.destroy()

        # MUDANÇA: Coluna 0 (Lista Rápida) = peso 1, Coluna 1 (Resumo Mensal) = peso 2 (Maior)
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=2)
        tab.grid_rowconfigure(1, weight=1)

        title = ctk.CTkLabel(tab, text="Contas a Vencer",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.grid(row=0, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="w")

        # Esquerda: Lista Simplificada
        self.due_bills_frame = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        self.due_bills_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

        ctk.CTkLabel(self.due_bills_frame, text="Próximos Vencimentos (Rápido)", font=ctk.CTkFont(weight="bold")).pack(
            pady=5)

        # Direita: Resumo Mensal (Balões)
        # Este é o container principal que vai conter os balões dos meses
        self.due_summary_frame = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        self.due_summary_frame.grid(row=1, column=1, padx=(0, 10), pady=10, sticky="nsew")

    def refresh_due_bills(self):
        """
        Atualiza Contas a Vencer (Somente Despesas, Agrupa Cartão, PT-BR)
        CORREÇÃO: Normaliza sinal negativo para recorrentes de despesa.
        """
        for w in self.due_bills_frame.winfo_children(): w.destroy()
        for w in self.due_summary_frame.winfo_children(): w.destroy()

        conn = get_conn()
        installments, recurring = get_due_bills(conn, self.username)

        # -------------------------------------------------------
        # LÓGICA DE AGRUPAMENTO (Mês a Mês)
        # -------------------------------------------------------
        monthly_data = {}

        # Agrupamento de Faturas de Cartão (Para lista rápida da esquerda)
        card_invoices = {}
        other_installments = []

        # 1. Processar Parcelas (Installments) - Já vêm negativas do banco
        for inst in installments:
            val = inst['amount']

            try:
                dt_obj = datetime.strptime(inst['due_date'], '%Y-%m-%d')
                mes_ano = dt_obj.strftime('%m/%Y')

                # Adicionar ao resumo mensal (Direita)
                if mes_ano not in monthly_data:
                    monthly_data[mes_ano] = {'total': 0.0, 'items': [], 'dt_obj': dt_obj}

                monthly_data[mes_ano]['total'] += val  # Soma negativo com negativo
                monthly_data[mes_ano]['items'].append({
                    'desc': inst['description'],
                    'day': dt_obj.day,
                    'val': val,
                    'type': 'Parcela'
                })

                # Lógica Cartão (Esquerda)
                acc = conn.execute("SELECT type, name FROM accounts WHERE id=?", (inst['account_id'],)).fetchone()
                if acc and acc['type'] == 'cartão_credito':
                    try:
                        key = (inst['account_id'], mes_ano, acc['name'])
                        if key not in card_invoices: card_invoices[key] = 0.0
                        card_invoices[key] += val
                    except:
                        pass
                else:
                    other_installments.append(inst)
            except:
                pass

        # 2. Processar Recorrentes (Recurring)
        # CORREÇÃO: Converter valor absoluto para negativo se for despesa
        today = date.today()
        for rec in recurring:
            if rec['type'] != 'expense': continue  # Pula receitas

            # Força sinal negativo para somar corretamente com as parcelas
            amount_neg = -abs(rec['amount'])

            try:
                base_dt = datetime.strptime(rec['next_due_date'], '%Y-%m-%d')
                # Projeta para 6 meses à frente
                for i in range(6):
                    proj_dt = add_months(base_dt.date(), i)
                    mes_ano = proj_dt.strftime('%m/%Y')

                    if mes_ano not in monthly_data:
                        monthly_data[mes_ano] = {'total': 0.0, 'items': [], 'dt_obj': proj_dt}

                    # Soma o valor negativo ao total
                    monthly_data[mes_ano]['total'] += amount_neg

                    monthly_data[mes_ano]['items'].append({
                        'desc': f"{rec['description']} (Recorrente)",
                        'day': proj_dt.day,
                        'val': amount_neg,  # Usa o valor negativo na lista também
                        'type': 'Fixa'
                    })
            except:
                pass

        conn.close()

        # -------------------------------------------------------
        # POPULAR LADO ESQUERDO (Lista Rápida - Só Próximos)
        # -------------------------------------------------------
        if not other_installments and not recurring and not card_invoices:
            ctk.CTkLabel(self.due_bills_frame, text="Nenhuma conta a vencer.").pack(padx=10, pady=10)

        if card_invoices:
            ctk.CTkLabel(self.due_bills_frame, text="Faturas de Cartão",
                         font=ctk.CTkFont(size=14, weight="bold", underline=True)).pack(anchor="w", padx=5,
                                                                                        pady=(10, 5))
            # Ordena por data (usando o string MM/AAAA de forma aproximada ou lógica melhor se necessário)
            for (acc_id, mes, acc_name), total in sorted(card_invoices.items(), key=lambda x: x[0][1]):
                card = ctk.CTkFrame(self.due_bills_frame, corner_radius=6)
                card.pack(fill="x", padx=5, pady=2)
                ctk.CTkLabel(card, text=f"{acc_name} ({mes})", font=ctk.CTkFont(size=12, weight="bold")).pack(
                    side="left", padx=10)
                ctk.CTkLabel(card, text=format_brl(total), font=ctk.CTkFont(size=12, weight="bold"),
                             text_color=COLOR_EXPENSE).pack(side="right", padx=10)

        others_exp = [i for i in other_installments if i['amount'] < 0]
        if others_exp:
            ctk.CTkLabel(self.due_bills_frame, text="Outras Contas",
                         font=ctk.CTkFont(size=14, weight="bold", underline=True)).pack(anchor="w", padx=5,
                                                                                        pady=(15, 5))
            for inst in others_exp:
                due_dt = datetime.strptime(inst['due_date'], '%Y-%m-%d')
                days = (due_dt.date() - date.today()).days
                color = COLOR_WARN if days <= 7 else "gray"

                card = ctk.CTkFrame(self.due_bills_frame, corner_radius=6)
                card.pack(fill="x", padx=5, pady=2)
                ctk.CTkLabel(card, text=inst['description'], font=ctk.CTkFont(size=12)).pack(side="left", padx=10)
                ctk.CTkLabel(card, text=f"{due_dt.strftime('%d/%m')}", font=ctk.CTkFont(size=11),
                             text_color=color).pack(side="left", padx=5)
                ctk.CTkLabel(card, text=format_brl(inst['amount']), font=ctk.CTkFont(size=12, weight="bold"),
                             text_color=COLOR_EXPENSE).pack(side="right", padx=10)

        # -------------------------------------------------------
        # POPULAR LADO DIREITO (Balões Mensais com Scroll)
        # -------------------------------------------------------

        # Ordenar meses cronologicamente
        sorted_months = sorted(monthly_data.items(), key=lambda x: (x[1]['dt_obj'].year, x[1]['dt_obj'].month))

        for mes_ano, data in sorted_months:
            total = data['total']
            items = data['items']

            # Se o total for 0 ou positivo (sem dívidas), pula
            if total >= 0: continue

            # --- O BALÃO (Card do Mês) ---
            balloon = ctk.CTkFrame(self.due_summary_frame, corner_radius=15, fg_color="#2b2b2b", border_width=1,
                                   border_color="#444")
            balloon.pack(fill="x", padx=10, pady=10)

            # Cabeçalho do Balão
            header = ctk.CTkFrame(balloon, fg_color="transparent", height=40)
            header.pack(fill="x", padx=15, pady=10)

            ctk.CTkLabel(header, text=f"📅 {mes_ano}", font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
            ctk.CTkLabel(header, text=f"Total: {format_brl(total)}",
                         font=ctk.CTkFont(size=18, weight="bold"), text_color=COLOR_EXPENSE).pack(side="right")

            ctk.CTkFrame(balloon, height=2, fg_color="gray").pack(fill="x", padx=10, pady=(0, 5))  # Linha separadora

            # --- SCROLL INTERNO PARA ITENS ---
            items_scroll = ctk.CTkScrollableFrame(balloon, height=150, fg_color="transparent")
            items_scroll.pack(fill="x", padx=5, pady=5)

            items.sort(key=lambda x: x['day'])

            for item in items:
                row = ctk.CTkFrame(items_scroll, fg_color="transparent", height=30)
                row.pack(fill="x", pady=2)

                ctk.CTkLabel(row, text=f"Dia {item['day']:02d}", font=ctk.CTkFont(size=12), width=50,
                             text_color="gray").pack(side="left")
                ctk.CTkLabel(row, text=item['desc'], font=ctk.CTkFont(size=13)).pack(side="left", padx=10)
                ctk.CTkLabel(row, text=format_brl(item['val']), font=ctk.CTkFont(size=13, weight="bold"),
                             text_color=COLOR_EXPENSE).pack(side="right", padx=10)

    # ===== Recorrentes =====
    def build_recurring(self):
        """Nova aba para transações recorrentes - CORRIGIDA"""
        tab = self.tabs["Recorrentes"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(2, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(tab, text="Transações Recorrentes",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="w")

        # Frame superior com botões e resumo
        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.grid(row=1, column=0, padx=10, pady=10, sticky="ew")
        top_frame.grid_columnconfigure(1, weight=1)

        # Botões à esquerda
        btn_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(btn_frame, text="Adicionar Recorrente",
                      command=self.open_recurring_editor).pack(side="left", padx=(0, 10))
        ctk.CTkButton(btn_frame, text="Recarregar", command=self.refresh_recurring,
                      fg_color="transparent", border_width=1).pack(side="left")

        # Resumo à direita
        self.recurring_summary_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        self.recurring_summary_frame.grid(row=0, column=1, sticky="e")

        self.lbl_recurring_total = ctk.CTkLabel(self.recurring_summary_frame,
                                                text="Carregando...",
                                                font=ctk.CTkFont(size=12))
        self.lbl_recurring_total.pack(anchor="e")

        self.recurring_frame = ctk.CTkScrollableFrame(tab)
        self.recurring_frame.grid(row=2, column=0, padx=10, pady=10, sticky="nsew")
        self.recurring_frame.grid_columnconfigure(0, weight=1)

    def refresh_recurring(self):
        """Atualiza a aba de transações recorrentes (Versão sem ocultar erros)"""
        # Limpa a área visual
        for w in self.recurring_frame.winfo_children():
            w.destroy()

        conn = get_conn()
        try:
            # MUDANÇA: Removido o filtro 'is_active=1' temporariamente para debug
            # e removido o bloco try/except que escondia erros reais
            query = """
                SELECT rt.*, c.name as category_name, a.name as account_name
                FROM recurring_transactions rt
                LEFT JOIN categories c ON c.id = rt.category_id
                LEFT JOIN accounts a ON a.id = rt.account_id
                WHERE rt.Usuario = ? 
                ORDER BY rt.next_due_date
            """
            recurring = conn.execute(query, (self.username,)).fetchall()
        except Exception as e:
            messagebox.showerror("Erro de Banco de Dados", f"Não foi possível carregar recorrentes:\n{e}")
            conn.close()
            return

        # Totais (Considerando apenas os ativos para a soma)
        total_income = sum(r['amount'] for r in recurring if r['type'] == 'income' and r['is_active'])
        total_expense = sum(r['amount'] for r in recurring if r['type'] == 'expense' and r['is_active'])

        self.lbl_recurring_total.configure(
            text=f"Receitas: {format_brl(total_income)} | Despesas: {format_brl(total_expense)}")

        if not recurring:
            ctk.CTkLabel(self.recurring_frame, text="Nenhuma transação encontrada.").pack(padx=10, pady=20)
            conn.close()
            return

        type_map = {'income': 'Receita', 'expense': 'Despesa'}
        freq_map = {'monthly': 'Mensal', 'weekly': 'Semanal', 'yearly': 'Anual', 'daily': 'Diária'}

        for rec in recurring:
            # Se não estiver ativo, mostramos com opacidade reduzida ou cor diferente
            is_active = rec['is_active']

            card_color = "#2b2b2b" if is_active else "#1f1f1f"  # Mais escuro se inativo
            card = ctk.CTkFrame(self.recurring_frame, corner_radius=8, fg_color=card_color)
            card.pack(fill="x", padx=10, pady=5)

            # Header
            header_frame = ctk.CTkFrame(card, fg_color="transparent")
            header_frame.pack(fill="x", padx=15, pady=10)

            desc_text = rec['description']
            if not is_active: desc_text += " (INATIVO)"

            amount_color = COLOR_INCOME if rec['type'] == 'income' else COLOR_EXPENSE
            if not is_active: amount_color = "gray"

            ctk.CTkLabel(header_frame, text=desc_text, font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")
            ctk.CTkLabel(header_frame, text=format_brl(rec['amount']), font=ctk.CTkFont(size=16, weight="bold"),
                         text_color=amount_color).pack(side="right")

            # Info
            info_frame = ctk.CTkFrame(card, fg_color="transparent")
            info_frame.pack(fill="x", padx=15, pady=(0, 10))

            # Tratamento seguro das colunas novas
            keys = rec.keys()
            curr_inst = rec['current_installment'] if 'current_installment' in keys else 0
            tot_inst = rec['total_installments'] if 'total_installments' in keys else 0

            type_pt = type_map.get(rec['type'], rec['type'])
            freq_pt = freq_map.get(rec['frequency'], rec['frequency'])

            if tot_inst and tot_inst > 0:
                freq_pt += f" ({curr_inst}/{tot_inst})"

            try:
                next_due = datetime.strptime(rec['next_due_date'], '%Y-%m-%d').strftime('%d/%m/%Y')
            except:
                next_due = rec['next_due_date']

            details = f"{type_pt}  |  {freq_pt}  |  Próx: {next_due}  |  Conta: {rec['account_name'] or 'N/A'}"
            ctk.CTkLabel(info_frame, text=details, font=ctk.CTkFont(size=12), text_color="gray").pack(anchor="w")

            # Botões
            btn_frame = ctk.CTkFrame(card, fg_color="transparent")
            btn_frame.pack(fill="x", padx=15, pady=(0, 10))

            ctk.CTkButton(btn_frame, text="Editar", width=80, height=25,
                          command=lambda r=rec: self.open_recurring_editor(r['id'])).pack(side="left", padx=(0, 10))

            label_btn = "Ativar" if not is_active else "Desativar"
            ctk.CTkButton(btn_frame, text=label_btn, width=80, height=25, fg_color="gray",
                          command=lambda r=rec: self.toggle_recurring_status(r['id'], not is_active)).pack(side="left")

        conn.close()

    def save_recurring(self):
        """Função separada para salvar recorrentes"""
        try:
            desc = self.ed_rec_desc.get().strip()
            amount = norm_decimal_br_to_float(self.ed_rec_amount.get())
            rec_type = "income" if self.cmb_rec_type.get() == "Receita" else "expense"

            freq_map_rev = {'Mensal': 'monthly', 'Semanal': 'weekly', 'Anual': 'yearly', 'Diária': 'daily'}
            freq = freq_map_rev.get(self.cmb_rec_freq.get(), 'monthly')

            start = parse_date_any(self.ed_rec_start.get())
            end_date = parse_date_any(self.ed_rec_end.get()) if self.ed_rec_end.get().strip() else None

            # Novos campos de parcelas
            curr_inst = to_int_safe(self.ed_rec_curr.get()) or 0
            total_inst = to_int_safe(self.ed_rec_total.get()) or 0

            category_name = self.cmb_rec_cat.get()
            account_name = self.cmb_rec_acc.get()
            prio_name = self.cmb_rec_prio.get()

            if not desc or not amount or not start or not account_name:
                messagebox.showwarning("Atenção", "Preencha os campos obrigatórios (*).", parent=self.editor_window)
                return

            conn_save = get_conn()
            cats_kv = get_all_categories_kv(conn_save, usuario=self.username)
            accs_kv = get_all_accounts_kv(conn_save, self.username)

            cat_id = cats_kv.get(category_name)
            acc_id = accs_kv.get(account_name)
            exp_type_id = self.exp_types_map.get(prio_name)

            next_due = self.calculate_next_due_date(start, freq)
            if datetime.strptime(start, '%Y-%m-%d').date() > date.today():
                next_due = start

            if self.editor_rec_id:
                conn_save.execute("""
                    UPDATE recurring_transactions 
                    SET description=?, amount=?, type=?, frequency=?, start_date=?, end_date=?,
                        category_id=?, account_id=?, expense_type_id=?, next_due_date=?,
                        current_installment=?, total_installments=?
                    WHERE id = ? AND Usuario = ?
                """, (desc, amount, rec_type, freq, start, end_date,
                      cat_id, acc_id, exp_type_id, next_due,
                      curr_inst, total_inst,
                      self.editor_rec_id, self.username))
            else:
                conn_save.execute("""
                    INSERT INTO recurring_transactions 
                    (description, amount, type, frequency, start_date, end_date, category_id, account_id, expense_type_id, next_due_date, current_installment, total_installments, Usuario)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (desc, amount, rec_type, freq, start, end_date,
                      cat_id, acc_id, exp_type_id, next_due,
                      curr_inst, total_inst,
                      self.username))

            conn_save.commit()
            conn_save.close()
            self.editor_window.destroy()
            self.refresh_recurring()

        except Exception as e:
            messagebox.showerror("Erro", f"{e}", parent=self.editor_window)

    def open_recurring_editor(self, rec_id=None):
        """
        Abre a janela de edição de recorrentes.
        CORREÇÃO: Converte explicitamente sqlite3.Row para dict para corrigir o erro .get()
        """
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus();
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)
        self.editor_window.geometry("500x780")
        self.editor_window.title("Transação Recorrente" if not rec_id else "Editar Transação Recorrente")

        self.editor_rec_id = rec_id

        conn = get_conn()

        # 1. Carregar Listas e Mapas
        accounts_kv = get_all_accounts_kv(conn, self.username)
        self.acc_map_inv = {v: k for k, v in accounts_kv.items()}  # ID -> Nome

        categories_kv = get_all_categories_kv(conn, usuario=self.username)
        self.cat_map_inv = {v: k for k, v in categories_kv.items()}  # ID -> Nome

        try:
            expense_types = conn.execute("SELECT id, name FROM expense_types WHERE Usuario = ? ORDER BY priority",
                                         (self.username,)).fetchall()
        except:
            expense_types = []

        self.exp_types_map = {row['name']: row['id'] for row in expense_types}
        self.exp_types_map_inv = {v: k for k, v in self.exp_types_map.items()}  # ID -> Nome

        # 2. Carregar Dados (CORREÇÃO DO ERRO AQUI)
        rec_data = {}  # Começa como dicionário vazio
        if rec_id:
            row = conn.execute("SELECT * FROM recurring_transactions WHERE id = ? AND Usuario = ?",
                               (rec_id, self.username)).fetchone()
            if row:
                # *** A MÁGICA ACONTECE AQUI ***
                # Convertemos a linha do banco (sqlite3.Row) para um dicionário Python (dict).
                # Isso habilita o uso de .get() e resolve o erro.
                rec_data = dict(row)

        conn.close()

        # --- UI ---
        form = ctk.CTkScrollableFrame(self.editor_window, fg_color="transparent")
        form.pack(padx=20, pady=20, fill="both", expand=True)

        ctk.CTkLabel(form, text="Descrição*").pack(anchor="w")
        self.ed_rec_desc = ctk.CTkEntry(form, placeholder_text="Ex: Empréstimo")
        self.ed_rec_desc.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Valor (R$)*").pack(anchor="w")
        self.ed_rec_amount = ctk.CTkEntry(form)
        self.ed_rec_amount.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Tipo*").pack(anchor="w")
        self.cmb_rec_type = ctk.CTkOptionMenu(form, values=["Despesa", "Receita"])
        self.cmb_rec_type.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Frequência*").pack(anchor="w")
        self.cmb_rec_freq = ctk.CTkOptionMenu(form, values=["Mensal", "Semanal", "Anual", "Diária"])
        self.cmb_rec_freq.pack(fill="x", pady=(0, 10))

        # Datas
        date_frame = ctk.CTkFrame(form, fg_color="transparent")
        date_frame.pack(fill="x", pady=(0, 10))

        f_start = ctk.CTkFrame(date_frame, fg_color="transparent")
        f_start.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkLabel(f_start, text="Início (DD/MM/AAAA)*").pack(anchor="w")
        self.ed_rec_start = ctk.CTkEntry(f_start)
        self.ed_rec_start.pack(fill="x")
        self.ed_rec_start.bind("<KeyRelease>", lambda e: self.format_date_entry(self.ed_rec_start))

        f_end = ctk.CTkFrame(date_frame, fg_color="transparent")
        f_end.pack(side="left", fill="x", expand=True, padx=(5, 0))
        ctk.CTkLabel(f_end, text="Fim (Opcional)").pack(anchor="w")
        self.ed_rec_end = ctk.CTkEntry(f_end, placeholder_text="Vazio = Eterno")
        self.ed_rec_end.pack(fill="x")
        self.ed_rec_end.bind("<KeyRelease>", lambda e: self.format_date_entry(self.ed_rec_end))

        # Parcelas
        parc_frame = ctk.CTkFrame(form, fg_color="transparent")
        parc_frame.pack(fill="x", pady=(0, 10))

        f_curr = ctk.CTkFrame(parc_frame, fg_color="transparent")
        f_curr.pack(side="left", fill="x", expand=True, padx=(0, 5))
        ctk.CTkLabel(f_curr, text="Parcela Atual").pack(anchor="w")
        self.ed_rec_curr = ctk.CTkEntry(f_curr, placeholder_text="Ex: 1")
        self.ed_rec_curr.pack(fill="x")

        f_tot = ctk.CTkFrame(parc_frame, fg_color="transparent")
        f_tot.pack(side="left", fill="x", expand=True, padx=(5, 0))
        ctk.CTkLabel(f_tot, text="Total Parcelas").pack(anchor="w")
        self.ed_rec_total = ctk.CTkEntry(f_tot, placeholder_text="Ex: 24")
        self.ed_rec_total.pack(fill="x")

        # Combos
        ctk.CTkLabel(form, text="Categoria").pack(anchor="w")
        self.cmb_rec_cat = ctk.CTkOptionMenu(form, values=[""] + list(categories_kv.keys()))
        self.cmb_rec_cat.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Prioridade").pack(anchor="w")
        self.cmb_rec_prio = ctk.CTkOptionMenu(form, values=[""] + list(self.exp_types_map.keys()))
        self.cmb_rec_prio.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Conta*").pack(anchor="w")
        self.cmb_rec_acc = ctk.CTkOptionMenu(form, values=[""] + list(accounts_kv.keys()))
        self.cmb_rec_acc.pack(fill="x", pady=(0, 20))

        # --- PREENCHIMENTO DOS DADOS ---
        # Agora rec_data é um dict seguro
        if rec_data:
            self.ed_rec_desc.delete(0, 'end');
            self.ed_rec_desc.insert(0, rec_data.get('description', ''))
            self.ed_rec_amount.delete(0, 'end');
            self.ed_rec_amount.insert(0, str(rec_data.get('amount', 0)).replace(".", ","))

            rec_type = rec_data.get('type', 'expense')
            self.cmb_rec_type.set("Receita" if rec_type == 'income' else "Despesa")

            freq_map = {'monthly': 'Mensal', 'weekly': 'Semanal', 'yearly': 'Anual', 'daily': 'Diária'}
            self.cmb_rec_freq.set(freq_map.get(rec_data.get('frequency'), 'Mensal'))

            # Datas
            if rec_data.get('start_date'):
                self.ed_rec_start.delete(0, 'end')
                try:
                    self.ed_rec_start.insert(0,
                                             datetime.strptime(rec_data['start_date'], '%Y-%m-%d').strftime('%d/%m/%Y'))
                except:
                    self.ed_rec_start.insert(0, str(rec_data['start_date']))

            if rec_data.get('end_date'):
                self.ed_rec_end.delete(0, 'end')
                try:
                    self.ed_rec_end.insert(0, datetime.strptime(rec_data['end_date'], '%Y-%m-%d').strftime('%d/%m/%Y'))
                except:
                    self.ed_rec_end.insert(0, str(rec_data['end_date']))

            # Parcelas
            curr = rec_data.get('current_installment')
            total = rec_data.get('total_installments')

            self.ed_rec_curr.delete(0, 'end')
            if curr is not None: self.ed_rec_curr.insert(0, str(curr))

            self.ed_rec_total.delete(0, 'end')
            if total is not None: self.ed_rec_total.insert(0, str(total))

            # Combos (Usando os mapas invertidos criados no início)
            cat_id = rec_data.get('category_id')
            if cat_id in self.cat_map_inv:
                self.cmb_rec_cat.set(self.cat_map_inv[cat_id])

            prio_id = rec_data.get('expense_type_id')
            if prio_id in self.exp_types_map_inv:
                self.cmb_rec_prio.set(self.exp_types_map_inv[prio_id])

            acc_id = rec_data.get('account_id')
            if acc_id in self.acc_map_inv:
                self.cmb_rec_acc.set(self.acc_map_inv[acc_id])

        # BOTÃO SALVAR
        ctk.CTkButton(form, text="Salvar", command=self.save_recurring,
                      fg_color=COLOR_INCOME, height=40).pack(fill="x", pady=20)

    def calculate_next_due_date(self, start_date, frequency):
        """Calcula a próxima data de vencimento baseada na frequência"""
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
        today = date.today()

        if frequency == 'daily':
            return today.isoformat()
        elif frequency == 'weekly':
            # Próxima ocorrência após hoje
            days_since_start = (today - start).days
            weeks = days_since_start // 7
            next_date = start + timedelta(days=(weeks + 1) * 7)
            return next_date.isoformat()
        elif frequency == 'monthly':
            # Próximo mês mantendo o dia
            next_date = start
            while next_date <= today:
                next_date = add_months(next_date, 1)
            return next_date.isoformat()
        elif frequency == 'yearly':
            # Próximo ano mantendo o dia
            next_date = start
            while next_date <= today:
                next_date = next_date.replace(year=next_date.year + 1)
            return next_date.isoformat()

        return today.isoformat()

    def toggle_recurring_status(self, rec_id, is_active):
        """Ativa/desativa transação recorrente"""
        try:
            conn = get_conn()
            conn.execute("""
                UPDATE recurring_transactions 
                SET is_active = ? 
                WHERE id = ? AND Usuario = ?
            """, (is_active, rec_id, self.username))
            conn.commit()
            conn.close()
            self.refresh_recurring()
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao alterar status: {e}")

            # ===== Aba Patrimônios (Assets) =====
    def build_assets(self):
        tab = self.tabs["Patrimônios"]
        for w in tab.winfo_children(): w.destroy()

        # Header
        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(top_frame, text="Meus Bens e Dívidas", font=ctk.CTkFont(size=24, weight="bold")).pack(
            side="left")
        ctk.CTkButton(top_frame, text="+ Novo Ativo", command=self.open_asset_editor).pack(side="right")

        # Scroll
        scroll = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        scroll.pack(fill="both", expand=True, padx=10, pady=10)

        conn = get_conn()
        assets = conn.execute("SELECT * FROM assets WHERE Usuario = ? ORDER BY current_value DESC",
                              (self.username,)).fetchall()
        conn.close()

        if not assets:
            ctk.CTkLabel(scroll, text="Nenhum bem cadastrado.").pack(pady=20)
            return

        # Totais
        total_bens = sum(a['current_value'] for a in assets if a['status'] == 'ativo')
        total_divida_fin = sum(
            a['financing_total_value'] for a in assets if a['is_financed'] and a['status'] == 'ativo')
        # Nota: O cálculo real da dívida restante deveria considerar o que já foi pago.
        # Por enquanto, mostra o total financiado original como referência ou precisaríamos calcular o saldo devedor.

        summary = ctk.CTkFrame(scroll, fg_color="#333")
        summary.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkLabel(summary, text=f"Patrimônio Bruto: {format_brl(total_bens)}", text_color=COLOR_INCOME,
                     font=ctk.CTkFont(weight="bold")).pack(side="left", padx=20, pady=10)
        ctk.CTkLabel(summary, text=f"Financiamentos (Total): {format_brl(total_divida_fin)}",
                     text_color=COLOR_EXPENSE, font=ctk.CTkFont(weight="bold")).pack(side="right", padx=20,
                                                                                     pady=10)

        for asset in assets:
            self.draw_asset_card(scroll, asset)

    def draw_asset_card(self, parent, asset):
        card = ctk.CTkFrame(parent, corner_radius=10, fg_color="#3a3a3a")
        card.pack(fill="x", padx=5, pady=5)

        # Coluna 1: Info
        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=15, pady=10)

        icons = {'veiculo': '🏍️', 'imovel': '🏠', 'eletronico': '💻', 'outro': '📦'}
        nome = f"{icons.get(asset['type'], '📦')} {asset['name']}"
        if asset['status'] == 'vendido': nome += " (VENDIDO)"

        ctk.CTkLabel(info, text=nome, font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(info, text=f"Valor Atual: {format_brl(asset['current_value'])}",
                     text_color=COLOR_INCOME).pack(anchor="w")

        # Coluna 2: Financiamento (Se houver)
        if asset['is_financed']:
            fin_frame = ctk.CTkFrame(card, fg_color="#222", corner_radius=6)
            fin_frame.pack(side="left", padx=10, pady=10)

            ctk.CTkLabel(fin_frame, text="ALIENAÇÃO FIDUCIÁRIA", font=ctk.CTkFont(size=10, weight="bold"),
                         text_color="#E67E22").pack(padx=5, pady=(2, 0))
            ctk.CTkLabel(fin_frame, text=f"Parcela: {format_brl(asset['financing_installment_value'])}",
                         font=ctk.CTkFont(size=11)).pack(padx=5, pady=(0, 2))

            # Botão Simular Antecipação
            ctk.CTkButton(card, text="Simular\nAntecipação", width=80, font=ctk.CTkFont(size=11),
                          fg_color="#27AE60", hover_color="#1E8449",
                          command=lambda: self.open_simulation_window(asset)).pack(side="right", padx=5)

        # Botões Editar/Excluir
        btn_f = ctk.CTkFrame(card, fg_color="transparent")
        btn_f.pack(side="right", padx=5)
        ctk.CTkButton(btn_f, text="✏️", width=30, command=lambda: self.open_asset_editor(asset['id'])).pack(
            pady=2)
        ctk.CTkButton(btn_f, text="🗑️", width=30, fg_color=COLOR_EXPENSE,
                      command=lambda: self.delete_asset(asset['id'])).pack(pady=2)

    def load_assets(self):
        for w in self.assets_scroll.winfo_children(): w.destroy()

        conn = get_conn()
        try:
            # Pega apenas ativos não vendidos para a soma principal
            assets = conn.execute("SELECT * FROM assets WHERE Usuario = ? ORDER BY current_value DESC",
                                  (self.username,)).fetchall()

            total_val = sum(a['current_value'] for a in assets if a['status'] == 'ativo')
            self.lbl_total_assets.configure(text=f"Total: {format_brl(total_val)}")

            if not assets:
                ctk.CTkLabel(self.assets_scroll, text="Nenhum bem cadastrado.").pack(pady=20)
                return

            for asset in assets:
                self.create_asset_card(asset)

        except Exception as e:
            print(f"Erro ao carregar assets: {e}")  # Evita crash se a tabela não existir
            ctk.CTkLabel(self.assets_scroll,
                         text="Tabela 'assets' não encontrada. Rode o SQL no DB Browser.").pack(
                pady=20)
        finally:
            conn.close()

    def create_asset_card(self, asset):
        # Estilo diferente se vendido
        bg_color = "#333333" if asset['status'] == 'ativo' else "#222222"
        fg_title = "white" if asset['status'] == 'ativo' else "gray"

        card = ctk.CTkFrame(self.assets_scroll, corner_radius=10, fg_color=bg_color)
        card.pack(fill="x", padx=10, pady=5)

        # Coluna 1: Ícone e Nome
        info_frame = ctk.CTkFrame(card, fg_color="transparent")
        info_frame.pack(side="left", fill="both", expand=True, padx=10, pady=10)

        icons = {'veiculo': '🏍️', 'imovel': '🏠', 'eletronico': '💻', 'outro': '📦'}
        icon = icons.get(asset['type'], '📦')

        title_text = f"{icon}  {asset['name']}"
        if asset['status'] == 'vendido': title_text += " (VENDIDO)"

        ctk.CTkLabel(info_frame, text=title_text, font=ctk.CTkFont(size=16, weight="bold"),
                     text_color=fg_title).pack(anchor="w")

        # Detalhes (Compra vs Atual)
        compra = asset['purchase_value'] or 0
        atual = asset['current_value'] or 0
        diff = atual - compra
        diff_color = COLOR_INCOME if diff >= 0 else COLOR_EXPENSE

        sub_text = f"Pago: {format_brl(compra)}  ➜  Atual: {format_brl(atual)}"
        if asset['status'] == 'ativo':
            sub_text += f"  (Valoriação: {diff:+.2f})"

        ctk.CTkLabel(info_frame, text=sub_text, font=ctk.CTkFont(size=12), text_color="gray").pack(anchor="w")

        # Botões
        btn_frame = ctk.CTkFrame(card, fg_color="transparent")
        btn_frame.pack(side="right", padx=10)

        ctk.CTkButton(btn_frame, text="✏️", width=40, fg_color="transparent", border_width=1,
                      command=lambda: self.open_asset_editor(asset['id'])).pack(side="left", padx=2)

        ctk.CTkButton(btn_frame, text="🗑️", width=40, fg_color="transparent", border_width=1,
                      hover_color=COLOR_EXPENSE,
                      command=lambda: self.delete_asset(asset['id'])).pack(side="left", padx=2)

    def open_asset_editor(self, asset_id=None):
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("Gestão de Ativo / Financiamento")
        self.editor_window.geometry("600x800")  # Aumentei um pouco
        self.editor_window.attributes("-topmost", True)

        self.editor_asset_id = asset_id
        data = {}
        if asset_id:
            conn = get_conn()
            row = conn.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
            conn.close()
            if row: data = dict(row)

        scroll = ctk.CTkScrollableFrame(self.editor_window, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=10)

        # --- DADOS BÁSICOS ---
        ctk.CTkLabel(scroll, text="Dados do Bem", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w")

        self.ed_asset_name = ctk.CTkEntry(scroll, placeholder_text="Nome (Ex: Honda Civic 2020)")
        self.ed_asset_name.pack(fill="x", pady=5)
        if data: self.ed_asset_name.insert(0, data.get('name', ''))

        # Descrição Detalhada (NOVO)
        ctk.CTkLabel(scroll, text="Descrição / Detalhes (Para a IA)",
                     font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", pady=(5, 0))
        self.txt_asset_desc = ctk.CTkTextbox(scroll, height=60, font=ctk.CTkFont(size=12))
        self.txt_asset_desc.pack(fill="x", pady=(0, 5))
        if data and data.get('description'):
            self.txt_asset_desc.insert("1.0", data.get('description'))

        row1 = ctk.CTkFrame(scroll, fg_color="transparent")
        row1.pack(fill="x")

        self.cmb_asset_type = ctk.CTkOptionMenu(row1,
                                                values=['veiculo', 'imovel', 'eletronico', 'outro', 'acao', 'fii'])
        self.cmb_asset_type.pack(side="left", fill="x", expand=True, padx=(0, 5))
        if data: self.cmb_asset_type.set(data.get('type', 'outro'))

        self.cmb_asset_status = ctk.CTkOptionMenu(row1, values=['ativo', 'vendido'])
        self.cmb_asset_status.pack(side="right", fill="x", expand=True, padx=(5, 0))
        if data: self.cmb_asset_status.set(data.get('status', 'ativo'))

        # Valores + Botão IA
        row2 = ctk.CTkFrame(scroll, fg_color="transparent")
        row2.pack(fill="x", pady=10)

        self.ed_asset_buy = ctk.CTkEntry(row2, placeholder_text="Valor Compra (R$)")
        self.ed_asset_buy.pack(side="left", fill="x", expand=True, padx=(0, 5))
        if data: self.ed_asset_buy.insert(0, str(data.get('purchase_value', 0)))

        # Campo Valor Atual + Botão Mágico
        curr_frame = ctk.CTkFrame(row2, fg_color="transparent")
        curr_frame.pack(side="right", fill="x", expand=True, padx=(5, 0))

        self.ed_asset_curr = ctk.CTkEntry(curr_frame, placeholder_text="Valor Atual")
        self.ed_asset_curr.pack(side="left", fill="x", expand=True)
        if data: self.ed_asset_curr.insert(0, str(data.get('current_value', 0)))

        # BOTÃO IA DE PRECIFICAÇÃO
        ctk.CTkButton(curr_frame, text="🤖 Consultar", width=40, fg_color="#8E44AD", hover_color="#9B59B6",
                      command=self.consult_asset_value_ai).pack(side="left", padx=(5, 0))

        # --- FINANCIAMENTO ---
        ctk.CTkFrame(scroll, height=2, fg_color="gray").pack(fill="x", pady=15)

        self.is_financed_var = ctk.BooleanVar(value=False)
        if data and data.get('is_financed'): self.is_financed_var.set(True)

        chk_financed = ctk.CTkSwitch(scroll, text="Alienação Fiduciária / Financiado",
                                     variable=self.is_financed_var, command=self.toggle_financing_fields)
        chk_financed.pack(anchor="w", pady=5)

        self.fin_frame = ctk.CTkFrame(scroll, fg_color="#2b2b2b", border_width=1, border_color="#444")
        self.fin_frame.pack(fill="x", pady=10)

        ctk.CTkLabel(self.fin_frame, text="Detalhes do Financiamento", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=10, pady=5)

        f_row1 = ctk.CTkFrame(self.fin_frame, fg_color="transparent")
        f_row1.pack(fill="x", padx=10, pady=5)
        self.ed_fin_total = ctk.CTkEntry(f_row1, placeholder_text="Valor Financiado (R$)")
        self.ed_fin_total.pack(side="left", fill="x", expand=True, padx=5)
        self.ed_fin_months = ctk.CTkEntry(f_row1, placeholder_text="Prazo (Meses)")
        self.ed_fin_months.pack(side="left", fill="x", expand=True, padx=5)

        f_row2 = ctk.CTkFrame(self.fin_frame, fg_color="transparent")
        f_row2.pack(fill="x", padx=10, pady=5)
        self.ed_fin_rate = ctk.CTkEntry(f_row2, placeholder_text="Juros Mensal (%)")
        self.ed_fin_rate.pack(side="left", fill="x", expand=True, padx=5)

        # Modelo + Info
        model_frame = ctk.CTkFrame(f_row2, fg_color="transparent")
        model_frame.pack(side="left", fill="x", expand=True, padx=5)
        self.cmb_fin_model = ctk.CTkOptionMenu(model_frame, values=['PRICE', 'SAC'])
        self.cmb_fin_model.pack(side="left", fill="x", expand=True)

        # BOTÃO INFO PRICE/SAC
        ctk.CTkButton(model_frame, text="?", width=25, fg_color="gray",
                      command=self.show_financing_info).pack(side="left", padx=(5, 0))

        f_row3 = ctk.CTkFrame(self.fin_frame, fg_color="transparent")
        f_row3.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(f_row3, text="Início:").pack(side="left", padx=5)
        self.ed_fin_start = ctk.CTkEntry(f_row3, placeholder_text="DD/MM/AAAA")
        self.ed_fin_start.pack(side="left", fill="x", expand=True, padx=5)
        self.ed_fin_start.bind("<KeyRelease>", lambda e: self.format_date_entry(self.ed_fin_start))

        if data and data.get('is_financed'):
            self.ed_fin_total.insert(0, str(data.get('financing_total_value', '')))
            self.ed_fin_months.insert(0, str(data.get('financing_term_months', '')))
            self.ed_fin_rate.insert(0, str(data.get('financing_interest_rate', '')))
            self.cmb_fin_model.set(data.get('financing_model', 'PRICE'))
            self.ed_fin_start.insert(0, data.get('financing_start_date', ''))

        ctk.CTkButton(self.fin_frame, text="Calcular Parcela Base", fg_color="#2980B9",
                      command=self.simulate_installment_on_editor).pack(pady=10, padx=10, fill="x")
        self.lbl_sim_result = ctk.CTkLabel(self.fin_frame, text="...", text_color="yellow")
        self.lbl_sim_result.pack(pady=5)

        self.toggle_financing_fields()
        ctk.CTkButton(scroll, text="SALVAR ATIVO", height=40, fg_color=COLOR_INCOME, command=self.save_asset).pack(
            fill="x", pady=20)


    def show_financing_info(self):
        msg = """SISTEMAS DE AMORTIZAÇÃO:

🟢 TABELA PRICE (Francês):
- Parcelas FIXAS do início ao fim.
- No começo, você paga muito juro e abate pouco da dívida.
- Comum em financiamento de veículos.

🔵 TABELA SAC (Constante):
- Parcelas DECRESCENTES (começa alta, termina baixa).
- Abatimento (amortização) é constante todo mês.
- Total de juros pago no final costuma ser MENOR que na Price.
- Comum em imóveis.
"""
        messagebox.showinfo("Price vs SAC", msg)

    def consult_asset_value_ai(self):
        """
        Versão V2: Contexto Reforçado com TIPO DO BEM para evitar alucinações.
        """
        name = self.ed_asset_name.get()
        desc = self.txt_asset_desc.get("1.0", "end").strip()
        asset_type = self.cmb_asset_type.get()  # <--- PEGA O TIPO (Veículo, Imóvel, etc)

        if not name:
            messagebox.showwarning("IA", "Preencha pelo menos o nome do bem.")
            return

        # Prompt Dinâmico baseado no Tipo
        contexto_extra = ""
        if asset_type == 'veiculo':
            contexto_extra = "Considere a Tabela FIPE vigente e o mercado de usados. Seja realista. Não confunda com itens de colecionador a menos que especificado."
        elif asset_type == 'imovel':
            contexto_extra = "Considere o preço médio do metro quadrado na região (se informada) ou médias nacionais para o padrão descrito."
        elif asset_type == 'acao' or asset_type == 'fii':
            contexto_extra = "Busque a cotação mais recente possível no mercado financeiro (B3)."

        prompt = f"""
        Atue como um avaliador perito e realista.
        Estou cadastrando um patrimônio do tipo: **{asset_type.upper()}**.

        Item: {name}
        Descrição: {desc}

        {contexto_extra}

        REGRAS CRÍTICAS:
        1. Se for um veículo comum (ex: moto, carro popular), o valor deve ser condizente com a realidade (milhares, não milhões).
        2. Se a descrição for vaga, assuma o modelo padrão/médio de mercado.

        Sua resposta deve seguir estritamente este formato:
        1. Breve justificativa (ex: "Baseado na FIPE de novembro/2025 para o modelo X...").
        2. Pule uma linha.
        3. Escreva: "VALOR_FINAL: X" (onde X é o valor numérico puro, usando PONTO para centavos e SEM separador de milhar. Exemplo: 15200.50).
        """

        # Feedback visual
        self.ed_asset_curr.delete(0, "end")
        self.ed_asset_curr.insert(0, "Analisando FIPE/Mercado...")
        self.update()

        def run():
            try:
                resp = self.gemini_ai.generate_content(prompt, use_search=True)

                import re
                # Regex mais robusto para pegar o número após VALOR_FINAL:
                match = re.search(r"VALOR_FINAL:\s*([0-9\.]+)", resp.replace(",", "."))
                # O replace acima garante que se a IA mandar 15.200,50 vire 15.200.50 para o regex pegar

                if match:
                    raw_num = match.group(1)
                    # Tratamento de erro crasso: Se tiver muitos pontos (ex: 1.650.000), remove os primeiros
                    if raw_num.count('.') > 1:
                        raw_num = raw_num.replace(".", "", raw_num.count('.') - 1)

                    try:
                        val_float = float(raw_num)
                        explanation = resp.split("VALOR_FINAL")[0].strip()

                        # Atualiza Interface na Thread Principal
                        self.ed_asset_curr.delete(0, "end")
                        self.ed_asset_curr.insert(0, f"{val_float:.2f}")

                        messagebox.showinfo("Avaliação IA 🤖",
                                            f"Valor Estimado: {format_brl(val_float)}\n\n"
                                            f"--- Fonte/Raciocínio ---\n{explanation}")

                    except ValueError:
                        self.ed_asset_curr.delete(0, "end")
                        messagebox.showwarning("IA", f"Valor numérico confuso. Veja a resposta:\n{resp}")
                else:
                    self.ed_asset_curr.delete(0, "end")
                    self.ed_asset_curr.insert(0, "0.00")
                    messagebox.showinfo("IA (Sem valor exato)", f"A IA não definiu um preço fixo:\n\n{resp}")

            except Exception as e:
                self.ed_asset_curr.delete(0, "end")
                messagebox.showerror("Erro IA", str(e))

        threading.Thread(target=run, daemon=True).start()

    def toggle_financing_fields(self):
        if self.is_financed_var.get():
            self.fin_frame.pack(fill="x", pady=10)
        else:
            self.fin_frame.pack_forget()

    def simulate_installment_on_editor(self):
        try:
            val = norm_decimal_br_to_float(self.ed_fin_total.get())
            rate = norm_decimal_br_to_float(self.ed_fin_rate.get())
            months = to_int_safe(self.ed_fin_months.get())
            model = self.cmb_fin_model.get()

            if model == 'PRICE':
                pmt = FinancialMath.calculate_pmt_price(val, rate, months)
                self.lbl_sim_result.configure(text=f"Parcela Fixa (Price): {format_brl(pmt)}")
            else:
                # SAC - Primeira parcela
                amort = val / months
                juros = val * (rate / 100.0)
                pmt = amort + juros
                self.lbl_sim_result.configure(text=f"1ª Parcela (SAC): {format_brl(pmt)} (Decrescente)")
        except:
            self.lbl_sim_result.configure(text="Preencha valores numéricos válidos")

    def save_asset(self):
        try:
            name = self.ed_asset_name.get()
            if not name: return

            # Dados Básicos
            vals = {
                'name': name,
                'type': self.cmb_asset_type.get(),
                'status': self.cmb_asset_status.get(),
                'purchase_value': norm_decimal_br_to_float(self.ed_asset_buy.get()),
                'current_value': norm_decimal_br_to_float(self.ed_asset_curr.get()),
                'Usuario': self.username,
                'is_financed': self.is_financed_var.get()
            }

            # Dados Financiamento
            if vals['is_financed']:
                vals['financing_total_value'] = norm_decimal_br_to_float(self.ed_fin_total.get())
                vals['financing_term_months'] = to_int_safe(self.ed_fin_months.get())
                vals['financing_interest_rate'] = norm_decimal_br_to_float(self.ed_fin_rate.get())
                vals['financing_model'] = self.cmb_fin_model.get()
                vals['financing_start_date'] = self.ed_fin_start.get()

                # Calcula parcela para salvar referência
                if vals['financing_model'] == 'PRICE':
                    vals['financing_installment_value'] = FinancialMath.calculate_pmt_price(
                        vals['financing_total_value'], vals['financing_interest_rate'],
                        vals['financing_term_months']
                    )
                else:
                    # SAC (Salva a primeira como referência, mas varia)
                    amort = vals['financing_total_value'] / vals['financing_term_months']
                    juros = vals['financing_total_value'] * (vals['financing_interest_rate'] / 100.0)
                    vals['financing_installment_value'] = amort + juros
            else:
                # Zera se não financiado
                vals['financing_total_value'] = 0
                vals['financing_term_months'] = 0
                vals['financing_interest_rate'] = 0
                vals['financing_installment_value'] = 0

            conn = get_conn()
            if self.editor_asset_id:
                # Update dinâmico
                set_clause = ", ".join([f"{k}=?" for k in vals.keys()])
                sql = f"UPDATE assets SET {set_clause} WHERE id=? AND Usuario=?"
                params = list(vals.values()) + [self.editor_asset_id, self.username]
                conn.execute(sql, params)
            else:
                # Insert dinâmico
                cols = ", ".join(vals.keys())
                placeholders = ", ".join(["?"] * len(vals))
                sql = f"INSERT INTO assets ({cols}) VALUES ({placeholders})"
                conn.execute(sql, list(vals.values()))

            conn.commit()
            conn.close()

            # Pós-Salvamento: Verificar Recorrente
            if vals['is_financed']:
                self.check_recurring_link(vals['name'], vals['financing_installment_value'])

            self.editor_window.destroy()
            self.build_assets()  # Refresh

        except Exception as e:
            messagebox.showerror("Erro", str(e))

    def check_recurring_link(self, asset_name, amount):
        """Verifica se existe despesa recorrente para o financiamento"""
        conn = get_conn()
        # Busca por valor aproximado (margem de 1 real) ou nome parecido
        res = conn.execute("""
            SELECT id FROM recurring_transactions 
            WHERE Usuario = ? AND (
                description LIKE ? OR 
                (amount BETWEEN ? AND ?)
            ) AND type='expense'
        """, (self.username, f"%{asset_name}%", amount - 5, amount + 5)).fetchone()
        conn.close()

        if not res:
            msg = f"⚠️ ATENÇÃO: O financiamento de '{asset_name}' foi salvo,\nmas não encontrei uma Despesa Recorrente cadastrada para ele.\n\nDeseja ir para a aba Recorrentes e cadastrar agora?"
            if messagebox.askyesno("Vínculo Financeiro", msg):
                self.select_tab("Recorrentes")
                # Poderíamos abrir o editor de recorrentes pré-preenchido aqui se quisesse

    def save_asset(self):
        try:
            # 1. Validação e Coleta Básica
            name = self.ed_asset_name.get().strip()
            if not name:
                messagebox.showwarning("Atenção", "O nome do bem é obrigatório.", parent=self.editor_window)
                return

            # Pega a descrição do Textbox (do índice 1.0 até o fim)
            description = self.txt_asset_desc.get("1.0", "end").strip()

            # Coleta valores formatados
            vals = {
                'name': name,
                'description': description,
                'type': self.cmb_asset_type.get(),
                'status': self.cmb_asset_status.get(),
                'purchase_value': norm_decimal_br_to_float(self.ed_asset_buy.get()),
                'current_value': norm_decimal_br_to_float(self.ed_asset_curr.get()),
                'is_financed': self.is_financed_var.get(),
                'Usuario': self.username
            }

            # 2. Lógica de Financiamento
            if vals['is_financed']:
                # Coleta dados numéricos do financiamento
                fin_total = norm_decimal_br_to_float(self.ed_fin_total.get())
                fin_months = to_int_safe(self.ed_fin_months.get())
                fin_rate = norm_decimal_br_to_float(self.ed_fin_rate.get())
                fin_model = self.cmb_fin_model.get()

                vals['financing_total_value'] = fin_total
                vals['financing_term_months'] = fin_months
                vals['financing_interest_rate'] = fin_rate
                vals['financing_model'] = fin_model
                vals['financing_start_date'] = self.ed_fin_start.get()

                # Calcula o valor da parcela para salvar como referência
                # (Usamos a classe FinancialMath que criamos)
                try:
                    if fin_model == 'PRICE':
                        # Parcela fixa
                        vals['financing_installment_value'] = FinancialMath.calculate_pmt_price(
                            fin_total, fin_rate, fin_months
                        )
                    else:
                        # SAC: Salva a 1ª parcela como referência (pois são decrescentes)
                        amortizacao = fin_total / fin_months if fin_months > 0 else 0
                        juros = fin_total * (fin_rate / 100.0)
                        vals['financing_installment_value'] = amortizacao + juros
                except:
                    vals['financing_installment_value'] = 0.0

            else:
                # Se desmarcou financiado, zera tudo para não ficar lixo no banco
                vals['financing_total_value'] = 0.0
                vals['financing_term_months'] = 0
                vals['financing_interest_rate'] = 0.0
                vals['financing_model'] = 'PRICE'
                vals['financing_start_date'] = None
                vals['financing_installment_value'] = 0.0

            # 3. Persistência no Banco de Dados
            conn = get_conn()

            if self.editor_asset_id:
                # UPDATE (Edição)
                # Monta a query dinamicamente baseada nas chaves do dict vals
                set_clause = ", ".join([f"{k} = ?" for k in vals.keys()])
                sql = f"UPDATE assets SET {set_clause} WHERE id = ? AND Usuario = ?"
                params = list(vals.values()) + [self.editor_asset_id, self.username]
                conn.execute(sql, params)
            else:
                # INSERT (Novo)
                # Adiciona data de aquisição automática (hoje) para novos registros
                vals['acquisition_date'] = date.today().isoformat()

                cols = ", ".join(vals.keys())
                placeholders = ", ".join(["?"] * len(vals))
                sql = f"INSERT INTO assets ({cols}) VALUES ({placeholders})"
                conn.execute(sql, list(vals.values()))

            conn.commit()
            conn.close()

            # 4. Verificação de Vínculo com Recorrentes
            # Se for financiado, verifica se o usuário já cadastrou a conta a pagar
            if vals['is_financed'] and vals['financing_installment_value'] > 0:
                self.check_recurring_link(vals['name'], vals['financing_installment_value'])

            # Finaliza
            self.editor_window.destroy()
            self.build_assets()  # Atualiza a tela de fundo

        except Exception as e:
            messagebox.showerror("Erro ao Salvar", f"Ocorreu um erro: {str(e)}", parent=self.editor_window)

    def delete_asset(self, asset_id):
        if messagebox.askyesno("Confirmar", "Excluir este bem?"):
            conn = get_conn()
            conn.execute("DELETE FROM assets WHERE id=?", (asset_id,))
            conn.commit()
            conn.close()
            self.load_assets()

    def open_simulation_window(self, asset):
        """Simulador Avançado de Antecipação (Valor Presente por Data)"""
        win = ctk.CTkToplevel(self)
        win.title(f"Simular Antecipação - {asset['name']}")
        win.geometry("600x550")
        win.attributes("-topmost", True)

        rate = asset['financing_interest_rate']
        pmt = asset['financing_installment_value']
        total_months = asset['financing_term_months']
        start_date_str = asset['financing_start_date']

        # Header
        header = ctk.CTkFrame(win, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(header, text=f"Parcela: {format_brl(pmt)}", font=ctk.CTkFont(size=16, weight="bold")).pack(
            side="left")
        ctk.CTkLabel(header, text=f"Juros: {rate}% a.m.", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#E67E22").pack(side="right")

        # Inputs
        frm = ctk.CTkFrame(win)
        frm.pack(pady=10, padx=20, fill="x")

        ctk.CTkLabel(frm, text="Data do Pagamento (Simulação):").pack(anchor="w", padx=10)
        ed_date = ctk.CTkEntry(frm, placeholder_text="DD/MM/AAAA")
        ed_date.insert(0, date.today().strftime("%d/%m/%Y"))  # Hoje como padrão
        ed_date.pack(fill="x", padx=10, pady=5)
        ed_date.bind("<KeyRelease>", lambda e: self.format_date_entry(ed_date))

        ctk.CTkLabel(frm, text="Quantas parcelas DO FINAL você quer antecipar?").pack(anchor="w", padx=10, pady=(10, 0))
        ed_qtd = ctk.CTkEntry(frm, placeholder_text="Ex: 12 (últimas 12)")
        ed_qtd.pack(fill="x", padx=10, pady=5)

        # Resultados
        res_frame = ctk.CTkFrame(win, fg_color="#2b2b2b", border_width=1, border_color="#444")
        res_frame.pack(fill="both", expand=True, padx=20, pady=10)

        lbl_info = ctk.CTkLabel(res_frame, text="Preencha e clique em Calcular",
                                font=ctk.CTkFont(family="Consolas", size=12), justify="left")
        lbl_info.pack(padx=10, pady=10)

        def calcular():
            try:
                n_antecipar = int(ed_qtd.get())
                sim_date = parse_date_any(ed_date.get())

                if n_antecipar <= 0 or not sim_date:
                    lbl_info.configure(text="Dados inválidos.")
                    return

                sim_date_obj = datetime.strptime(sim_date, "%Y-%m-%d").date()
                start_date_obj = datetime.strptime(start_date_str,
                                                   "%d/%m/%Y").date() if '/' in start_date_str else datetime.strptime(
                    start_date_str, "%Y-%m-%d").date()

                # Calcular quais são as parcelas do final
                # Ex: Prazo 48 meses. Quero pagar as 5 últimas (44, 45, 46, 47, 48).
                last_parcel_idx = total_months
                first_parcel_idx_to_pay = total_months - n_antecipar + 1

                if first_parcel_idx_to_pay < 1:
                    lbl_info.configure(text=f"Erro: O contrato só tem {total_months} parcelas.")
                    return

                total_present_value = 0.0
                details = ""

                # Loop pelas parcelas que serão pagas
                for p_num in range(first_parcel_idx_to_pay, last_parcel_idx + 1):
                    # Data de vencimento original dessa parcela
                    due_date = add_months(start_date_obj, p_num)

                    # Diferença em meses entre a data da simulação e o vencimento
                    # (Simplificação: dias / 30)
                    days_diff = (due_date - sim_date_obj).days
                    months_diff = days_diff / 30.0

                    if months_diff <= 0:
                        # Vencida ou vence hoje (sem desconto)
                        vp = pmt
                    else:
                        # Valor presente
                        vp = FinancialMath.calculate_present_value_of_future_payment(pmt, rate, months_diff)

                    total_present_value += vp
                    if p_num == first_parcel_idx_to_pay or p_num == last_parcel_idx:
                        details += f"Parc {p_num} ({due_date.strftime('%m/%y')}): {format_brl(pmt)} -> {format_brl(vp)}\n"

                original_total = pmt * n_antecipar
                discount = original_total - total_present_value
                perc = (discount / original_total) * 100

                txt = f"RESUMO DA ANTECIPAÇÃO\n"
                txt += f"---------------------\n"
                txt += f"Parcelas: {first_parcel_idx_to_pay} até {last_parcel_idx}\n"
                txt += f"Data Pagamento: {sim_date_obj.strftime('%d/%m/%Y')}\n\n"
                txt += f"Valor Original:   {format_brl(original_total)}\n"
                txt += f"Valor Com Desconto: {format_brl(total_present_value)}\n"
                txt += f"ECONOMIA:         {format_brl(discount)} ({perc:.1f}%)\n\n"
                txt += "Detalhes (Primeira e Última):\n" + details

                lbl_info.configure(text=txt)

            except Exception as e:
                lbl_info.configure(text=f"Erro no cálculo: {str(e)}")

        ctk.CTkButton(win, text="CALCULAR DESCONTO", fg_color="#27AE60", hover_color="#1E8449", command=calcular).pack(
            fill="x", padx=20, pady=(0, 20))




    # ===== Relatórios =====
    def build_reports(self):
        """Aba de Relatórios - Central Completa com Abas Internas"""
        tab = self.tabs["Relatórios"]
        for w in tab.winfo_children(): w.destroy()

        title = ctk.CTkLabel(tab, text="Central de Relatórios",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(padx=10, pady=(0, 10), anchor="w")

        # Criar Abas Internas
        self.report_tabs = ctk.CTkTabview(tab)
        self.report_tabs.pack(fill="both", expand=True, padx=10, pady=10)

        # Definir as abas
        self.report_tabs.add("Exportações")
        self.report_tabs.add("Cartões")
        self.report_tabs.add("Balanço")
        self.report_tabs.add("Gráficos")

        # Construir o conteúdo de cada aba
        self.build_reports_exports(self.report_tabs.tab("Exportações"))
        self.build_reports_cards(self.report_tabs.tab("Cartões"))
        self.build_reports_balance(self.report_tabs.tab("Balanço"))
        self.build_reports_charts(self.report_tabs.tab("Gráficos"))

    def build_reports_exports(self, parent):
        """Aba 1: Exportações (CSV, Excel) - Restaurado"""

        # Filtros de Data
        filter_frame = ctk.CTkFrame(parent, fg_color="transparent")
        filter_frame.pack(fill="x", padx=10, pady=20)

        ctk.CTkLabel(filter_frame, text="Período:", font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", padx=5)

        self.report_start = ctk.CTkEntry(filter_frame, placeholder_text="Início (DD/MM/AAAA)", width=140)
        self.report_start.pack(side="left", padx=5)
        self.report_start.bind("<KeyRelease>", lambda e: self.format_date_entry(self.report_start))

        # Default: Início do mês
        self.report_start.insert(0, date.today().replace(day=1).strftime("%d/%m/%Y"))

        self.report_end = ctk.CTkEntry(filter_frame, placeholder_text="Fim (DD/MM/AAAA)", width=140)
        self.report_end.pack(side="left", padx=5)
        self.report_end.bind("<KeyRelease>", lambda e: self.format_date_entry(self.report_end))

        # Default: Hoje
        self.report_end.insert(0, date.today().strftime("%d/%m/%Y"))

        # Botões
        btn_frame = ctk.CTkFrame(parent, fg_color="transparent")
        btn_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(btn_frame, text="Formatos Disponíveis:", font=ctk.CTkFont(size=12)).pack(anchor="w", pady=(0, 5))

        # CSV
        ctk.CTkButton(btn_frame, text="📄 Exportar CSV",
                      command=lambda: self.export_report("transactions_csv"),
                      width=150, height=40).pack(side="left", padx=5)

        # Excel
        ctk.CTkButton(btn_frame, text="📊 Exportar Excel",
                      command=lambda: self.export_report("transactions_excel"),
                      width=150, height=40, fg_color="#27AE60", hover_color="#1E8449").pack(side="left", padx=5)

        # PDF (Aviso)
        ctk.CTkButton(btn_frame, text="📑 PDF (Lista Simples)",
                      command=lambda: messagebox.showinfo("Info",
                                                          "Exportação PDF completa em desenvolvimento.\nUse Excel para melhor formatação."),
                      width=150, height=40, fg_color="#C0392B", hover_color="#922B21").pack(side="left", padx=5)

    def build_reports_cards(self, parent):
        """Aba 2: Relatórios de Cartão de Crédito"""

        # Seletor de Cartão
        sel_frame = ctk.CTkFrame(parent, fg_color="transparent")
        sel_frame.pack(fill="x", padx=10, pady=20)

        conn = get_conn()
        cards = conn.execute("SELECT id, name FROM accounts WHERE type='cartão_credito' AND Usuario=?",
                             (self.username,)).fetchall()
        conn.close()

        card_map = {c['name']: c['id'] for c in cards}

        ctk.CTkLabel(sel_frame, text="Selecione o Cartão:").pack(side="left", padx=5)
        cmb_card = ctk.CTkOptionMenu(sel_frame, values=list(card_map.keys()) or ["Nenhum"])
        cmb_card.pack(side="left", padx=5)

        ctk.CTkLabel(sel_frame, text="Competência (MM/AAAA):").pack(side="left", padx=(20, 5))
        ed_comp = ctk.CTkEntry(sel_frame, width=100, placeholder_text="MM/AAAA")
        ed_comp.pack(side="left", padx=5)
        ed_comp.bind("<KeyRelease>", lambda e: self.format_month_year_generic(ed_comp))

        # Área de Texto para o Relatório
        res_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(family="Consolas", size=12))
        res_text.pack(fill="both", expand=True, padx=10, pady=10)

        def gerar_relatorio_fatura():
            card_name = cmb_card.get()
            comp = ed_comp.get()

            if not card_name or card_name == "Nenhum" or len(comp) < 7:
                messagebox.showwarning("Atenção", "Selecione cartão e mês/ano válidos.")
                return

            card_id = card_map[card_name]

            # Lógica simplificada para pegar o mês inteiro (já que a lógica exata de fechamento é complexa)
            try:
                m, y = map(int, comp.split('/'))
                start = date(y, m, 1)
                last_day = calendar.monthrange(y, m)[1]
                end = date(y, m, last_day)

                conn = get_conn()
                # Transações
                txs = get_transactions_by_date_range(conn, card_id, start, end, self.username)
                # Parcelas
                inst = get_installments_details_for_period(conn, card_id, start, end, self.username)
                conn.close()

                # Montar Texto
                txt = f"RELATÓRIO DE FATURA - {card_name} - {comp}\n"
                txt += "=" * 60 + "\n\n"

                total = 0.0

                if txs:
                    txt += "--- COMPRAS À VISTA / TARIFAS ---\n"
                    for t in txs:
                        txt += f"{parse_date_any(t['posted_date']).strftime('%d/%m')} | {t['description']:<30} | {format_brl(t['amount'])}\n"
                        total += t['amount']
                    txt += "\n"

                if inst:
                    txt += "--- PARCELAMENTOS ---\n"
                    for i in inst:
                        txt += f"{parse_date_any(i['due_date']).strftime('%d/%m')} | {i['description']:<30} | {format_brl(i['amount'])}\n"
                        total += i['amount']

                txt += "\n" + "=" * 60 + "\n"
                txt += f"TOTAL DA FATURA: {format_brl(total)}\n"

                res_text.delete("1.0", "end")
                res_text.insert("1.0", txt)

            except Exception as e:
                messagebox.showerror("Erro", str(e))

        ctk.CTkButton(sel_frame, text="Gerar Relatório", command=gerar_relatorio_fatura).pack(side="left", padx=20)

    def build_reports_balance(self, parent):
        """Aba 3: Balanço Patrimonial + Gráfico de Evolução"""

        # Header com Resumo
        conn = get_conn()
        accounts = get_accounts_with_balance_cached(conn, self.username)
        conn.close()

        total_ativos = sum(a['Saldo'] for a in accounts if a['Saldo'] > 0)
        total_passivos = sum(a['Saldo'] for a in accounts if a['Saldo'] < 0)
        patrimonio = total_ativos + total_passivos

        info_frame = ctk.CTkFrame(parent, fg_color="transparent")
        info_frame.pack(fill="x", padx=10, pady=10)

        # Cards de Resumo
        def create_card(title, val, color):
            f = ctk.CTkFrame(info_frame)
            f.pack(side="left", expand=True, fill="both", padx=5)
            ctk.CTkLabel(f, text=title, font=ctk.CTkFont(size=12)).pack(pady=(10, 0))
            ctk.CTkLabel(f, text=format_brl(val), font=ctk.CTkFont(size=18, weight="bold"), text_color=color).pack(
                pady=(0, 10))

        create_card("Ativos (Contas+Inv)", total_ativos, COLOR_INCOME)
        create_card("Passivos (Dívidas)", total_passivos, COLOR_EXPENSE)
        create_card("Patrimônio Líquido", patrimonio, COLOR_NEUTRAL)

        # Botão do Gráfico de Evolução (Aquele que criamos antes)
        ctk.CTkButton(parent, text="📈 Ver Gráfico de Evolução Patrimonial (12 Meses)",
                      command=self.show_net_worth_chart,
                      height=40, fg_color="#8E44AD", hover_color="#9B59B6").pack(fill="x", padx=20, pady=20)

        # Lista detalhada
        list_frame = ctk.CTkScrollableFrame(parent, label_text="Detalhamento por Conta")
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)

        for acc in accounts:
            row = ctk.CTkFrame(list_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=acc['name'], width=200, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=acc['type'], width=100, text_color="gray").pack(side="left")

            cor = COLOR_INCOME if acc['Saldo'] >= 0 else COLOR_EXPENSE
            ctk.CTkLabel(row, text=format_brl(acc['Saldo']), text_color=cor, font=ctk.CTkFont(weight="bold")).pack(
                side="right")

    def build_reports_charts(self, parent):
        """Aba 4: Gráficos (Pizza Detalhada)"""

        # Filtros
        filter_frame = ctk.CTkFrame(parent, fg_color="transparent")
        filter_frame.pack(fill="x", padx=10, pady=10)

        self.chart_start = ctk.CTkEntry(filter_frame, width=100)
        self.chart_start.pack(side="left", padx=5)
        self.chart_start.insert(0, (date.today() - timedelta(days=30)).strftime("%d/%m/%Y"))

        self.chart_end = ctk.CTkEntry(filter_frame, width=100)
        self.chart_end.pack(side="left", padx=5)
        self.chart_end.insert(0, date.today().strftime("%d/%m/%Y"))

        def atualizar_grafico():
            try:
                s = parse_date_any(self.chart_start.get())
                e = parse_date_any(self.chart_end.get())
                self.render_report_pie_chart(chart_area, s, e)
            except:
                pass

        ctk.CTkButton(filter_frame, text="Atualizar", command=atualizar_grafico, width=80).pack(side="left", padx=10)

        # Área do Gráfico
        chart_area = ctk.CTkFrame(parent, fg_color="#2b2b2b")
        chart_area.pack(fill="both", expand=True, padx=10, pady=10)

        # Renderizar inicial
        self.after(500, atualizar_grafico)

    def render_report_pie_chart(self, master_frame, start_date, end_date):
        """Renderiza o gráfico de pizza grande na aba de relatórios"""
        for w in master_frame.winfo_children(): w.destroy()

        if not HAS_MATPLOTLIB: return

        conn = get_conn()
        data = get_expenses_by_category(conn, start_date, end_date, self.username)
        conn.close()

        if not data:
            ctk.CTkLabel(master_frame, text="Sem dados para o período.").pack(expand=True)
            return

        labels = [row['category_name'] for row in data]
        sizes = [row['total'] for row in data]

        # Gráfico maior e mais detalhado
        fig = Figure(figsize=(7, 6), dpi=100)
        fig.patch.set_facecolor('#2b2b2b')
        ax = fig.add_subplot(111)
        ax.set_facecolor('#2b2b2b')

        # Cores personalizadas
        import matplotlib.cm as cm
        import numpy as np
        colors = cm.viridis(np.linspace(0, 1, len(sizes)))

        wedges, texts, autotexts = ax.pie(
            sizes, autopct='%1.1f%%', startangle=140,
            colors=colors, pctdistance=0.85,
            textprops=dict(color="w")
        )

        # Donut Chart
        centre_circle = mpatches.Circle((0, 0), 0.70, fc='#2b2b2b')
        fig.gca().add_artist(centre_circle)

        ax.legend(wedges, labels, title="Categorias", loc="center left", bbox_to_anchor=(1, 0, 0.5, 1))
        ax.set_title(f"Distribuição de Gastos\n{format_brl(sum(sizes))}", color="white", fontsize=14)

        canvas = FigureCanvasTkAgg(fig, master=master_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def format_month_year_generic(self, entry):
        """Auxiliar para formatar MM/AAAA em qualquer campo"""
        text = entry.get().replace("/", "")
        if len(text) > 6: text = text[:6]
        if len(text) > 2: text = f"{text[:2]}/{text[2:]}"
        entry.delete(0, "end")
        entry.insert(0, text)

    def show_net_worth_chart(self):
        """Gera e exibe o gráfico de evolução patrimonial dos últimos 12 meses"""
        if not HAS_MATPLOTLIB:
            messagebox.showerror("Erro", "Matplotlib não instalado. Instale com: pip install matplotlib")
            return

        # Janela Pop-up
        win = ctk.CTkToplevel(self)
        win.title("Evolução Patrimonial")
        win.geometry("900x600")
        win.attributes("-topmost", True)

        conn = get_conn()
        today = date.today()
        dates = []
        patrimonio_values = []

        # Loop reverso: do mês atual para 11 meses atrás
        for i in range(11, -1, -1):
            # Calcula a data alvo (voltando i meses)
            target_dt_obj = add_months(today, -i)

            # Pega o último dia daquele mês para fechar o balanço mensal
            last_day = calendar.monthrange(target_dt_obj.year, target_dt_obj.month)[1]
            cutoff_date = date(target_dt_obj.year, target_dt_obj.month, last_day).isoformat()

            # QUERY PODEROSA:
            # Soma (Saldo Inicial da Conta) + (Soma de todas as transações ATÉ aquela data)
            # Isso reconstrói o saldo histórico exato daquele dia.
            query = """
                SELECT 
                    SUM(a.opening_balance + COALESCE((
                        SELECT SUM(t.amount) 
                        FROM transactions t 
                        WHERE t.account_id = a.id AND t.posted_date <= ?
                    ), 0)) as total
                FROM accounts a
                WHERE a.Usuario = ?
            """
            res = conn.execute(query, (cutoff_date, self.username)).fetchone()
            val = res['total'] if res['total'] else 0.0

            # Formata data para o eixo X (ex: "11/25")
            dates.append(target_dt_obj.strftime('%m/%y'))
            patrimonio_values.append(val)

        conn.close()

        # --- Configuração Visual do Gráfico (Matplotlib) ---
        fig = Figure(figsize=(8, 5), dpi=100)
        fig.patch.set_facecolor('#2b2b2b')  # Fundo da janela
        ax = fig.add_subplot(111)
        ax.set_facecolor('#2b2b2b')  # Fundo do gráfico

        # Cor da linha: Verde se terminou positivo, Vermelho se negativo
        line_color = '#2ECC71' if patrimonio_values[-1] >= 0 else '#E74C3C'

        # Plotagem
        ax.plot(dates, patrimonio_values, marker='o', linestyle='-', color=line_color, linewidth=3)

        # Preenchimento suave abaixo da linha
        ax.fill_between(dates, patrimonio_values, color=line_color, alpha=0.1)

        # Estilização dos eixos e textos
        ax.set_title("Evolução do Patrimônio Líquido (Últimos 12 Meses)", color='white', fontsize=14, pad=20)
        ax.tick_params(axis='x', colors='white', rotation=45)
        ax.tick_params(axis='y', colors='white')

        # Remove bordas feias
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['bottom'].set_color('#555')
        ax.spines['left'].set_color('#555')

        ax.grid(True, linestyle='--', alpha=0.2, color='white')

        # Adicionar valores escritos em cima de cada ponto (Rótulos de Dados)
        for i, v in enumerate(patrimonio_values):
            # Formata valor curto (ex: 15k) para não poluir
            val_str = f"{v / 1000:.1f}k"
            ax.text(i, v, val_str, color='white', ha='center', va='bottom', fontsize=9, fontweight='bold')

        # Renderizar no Tkinter
        canvas = FigureCanvasTkAgg(fig, master=win)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=10)

    def refresh_reports(self):
        """Atualiza a aba de relatórios"""
        pass

    def export_report(self, report_type):
        """Exporta relatório no formato especificado"""
        try:
            start_date = parse_date_any(self.report_start.get()) if self.report_start.get() else date.today().replace(
                day=1)
            end_date = parse_date_any(self.report_end.get()) if self.report_end.get() else date.today()

            if not start_date or not end_date:
                messagebox.showwarning("Atenção", "Informe datas válidas no formato DD/MM/AAAA")
                return

            conn = get_conn()

            if report_type == "transactions_csv":
                self.export_transactions_csv(conn, start_date, end_date)
            elif report_type == "transactions_excel":
                self.export_transactions_excel(conn, start_date, end_date)
            elif report_type == "transactions_pdf":
                self.export_transactions_pdf(conn, start_date, end_date)
            elif report_type == "invoices":
                self.export_invoices_report(conn, start_date, end_date)

            conn.close()
            messagebox.showinfo("Sucesso", f"Relatório {report_type} exportado com sucesso!")

        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao exportar relatório: {e}")

    def export_transactions_csv(self, conn, start_date, end_date):
        """Exporta transações para CSV"""
        transactions = conn.execute("""
            SELECT t.posted_date, t.description, t.amount, a.name as account_name, c.name as category_name
            FROM transactions t
            JOIN accounts a ON t.account_id = a.id
            LEFT JOIN categories c ON t.category_id = c.id
            WHERE t.posted_date BETWEEN ? AND ? AND a.Usuario = ?
            ORDER BY t.posted_date DESC
        """, (start_date, end_date, self.username)).fetchall()

        if not transactions:
            messagebox.showwarning("Aviso", "Nenhuma transação encontrada no período selecionado")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            title="Salvar relatório CSV"
        )

        if filename:
            with open(filename, 'w', encoding='utf-8', newline='') as f:
                import csv
                writer = csv.writer(f, delimiter=';')
                writer.writerow(['Data', 'Descrição', 'Valor', 'Conta', 'Categoria'])
                for tx in transactions:
                    writer.writerow([
                        tx['posted_date'],
                        tx['description'],
                        f"{tx['amount']:.2f}",
                        tx['account_name'],
                        tx['category_name'] or ''
                    ])

    def export_transactions_excel(self, conn, start_date, end_date):
        """Exporta transações para Excel"""
        try:
            import openpyxl
        except ImportError:
            messagebox.showerror("Erro", "Biblioteca openpyxl não instalada. Execute: pip install openpyxl")
            return

        transactions = conn.execute("""
            SELECT t.posted_date, t.description, t.amount, a.name as account_name, c.name as category_name
            FROM transactions t
            JOIN accounts a ON t.account_id = a.id
            LEFT JOIN categories c ON t.category_id = c.id
            WHERE t.posted_date BETWEEN ? AND ? AND a.Usuario = ?
            ORDER BY t.posted_date DESC
        """, (start_date, end_date, self.username)).fetchall()

        if not transactions:
            messagebox.showwarning("Aviso", "Nenhuma transação encontrada no período selecionado")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            title="Salvar relatório Excel"
        )

        if filename:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Transações"

            # Cabeçalhos
            headers = ['Data', 'Descrição', 'Valor', 'Conta', 'Categoria']
            for col, header in enumerate(headers, 1):
                ws.cell(row=1, column=col, value=header)

            # Dados
            for row, tx in enumerate(transactions, 2):
                ws.cell(row=row, column=1, value=tx['posted_date'])
                ws.cell(row=row, column=2, value=tx['description'])
                ws.cell(row=row, column=3, value=float(tx['amount']))
                ws.cell(row=row, column=4, value=tx['account_name'])
                ws.cell(row=row, column=5, value=tx['category_name'] or '')

            wb.save(filename)

    def export_transactions_pdf(self, conn, start_date, end_date):
        """Exporta transações para PDF"""
        messagebox.showinfo("Info", "Exportação PDF em desenvolvimento")
        # Implementar com reportlab

    def export_invoices_report(self, conn, start_date, end_date):
        """Exporta relatório de faturas"""
        messagebox.showinfo("Info", "Relatório de faturas em desenvolvimento")

    # ===== Logs =====
    def build_logs(self):
        """Aba Logs com visual melhorado"""
        tab = self.tabs["Logs"]
        for w in tab.winfo_children(): w.destroy()

        title = ctk.CTkLabel(tab, text="Logs de Atividade",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(padx=10, pady=(0, 10), anchor="w")

        action_frame = ctk.CTkFrame(tab, fg_color="transparent")
        action_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkButton(action_frame, text="Recarregar", command=self.refresh_logs).pack(side="left")
        ctk.CTkButton(action_frame, text="Limpar Logs", command=self.clear_logs,
                      fg_color=COLOR_EXPENSE, hover_color="#C0392B").pack(side="right")

        # Textbox ajustada
        self.logs_text = ctk.CTkTextbox(tab, height=400,
                                        font=ctk.CTkFont(family="Consolas", size=14), # Fonte maior e monospace
                                        fg_color="#1a1a1a", # Fundo escuro
                                        text_color="#dddddd") # Texto claro
        self.logs_text.pack(padx=10, pady=10, fill="both", expand=True)

    def refresh_logs(self):
        """Atualiza a aba de logs - versão simplificada para CTkTextbox"""
        conn = get_conn()
        logs = conn.execute("""
            SELECT timestamp, activity_type, description, details 
            FROM activity_logs 
            WHERE Usuario = ? 
            ORDER BY timestamp DESC
            LIMIT 100
        """, (self.username,)).fetchall()

        self.logs_text.delete("1.0", "end")

        for log in logs:
            timestamp = datetime.strptime(log['timestamp'], '%Y-%m-%d %H:%M:%S').strftime('%d/%m/%Y %H:%M')

            # Formatação simples sem tags
            self.logs_text.insert("end", f"{timestamp} - {log['activity_type']}: {log['description']}\n")

            if log['details']:
                self.logs_text.insert("end", f"   📋 {log['details']}\n")

            self.logs_text.insert("end", "─" * 80 + "\n")

        conn.close()

    def export_logs(self):
        """Exporta logs para arquivo"""
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt")],
            title="Salvar logs"
        )

        if filename:
            logs_content = self.logs_text.get("1.0", "end")
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(logs_content)

    def clear_logs(self):
        """Limpa os logs"""
        if messagebox.askyesno("Confirmar", "Tem certeza que deseja limpar todos os logs?"):
            conn = get_conn()
            conn.execute("DELETE FROM activity_logs WHERE Usuario = ?", (self.username,))
            conn.commit()
            conn.close()
            self.refresh_logs()

    def configure_text_tags(self):
        """Configura tags básicas para o CTkTextbox (se suportado)"""
        try:
            # Tente configurar tags se o método existir
            if hasattr(self.logs_text, 'tag_configure'):
                self.logs_text.tag_configure("bold", font=ctk.CTkFont(weight="bold"))
                self.logs_text.tag_configure("timestamp", foreground="#888888")
                self.logs_text.tag_configure("activity_type", foreground="#3498DB")
        except Exception as e:
            # Ignore erros se não suportado
            print(f"Tags não suportadas no CTkTextbox: {e}")
            pass

    def log_activity(self, activity_type, description, details=None):
        """Registra uma atividade nos logs"""
        conn = get_conn()
        conn.execute("""
            INSERT INTO activity_logs (activity_type, description, details, Usuario)
            VALUES (?, ?, ?, ?)
        """, (activity_type, description, details, self.username))
        conn.commit()
        conn.close()
        self.refresh_logs()

    # ===== Chat IA =====
    def build_chat_ai(self):
        """Constroi a interface do Chat IA no estilo original"""
        tab = self.tabs["Chat IA"]
        for w in tab.winfo_children():
            w.destroy()

        # Configuração do grid principal
        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        # Header
        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")

        title = ctk.CTkLabel(top_frame, text="Chat IA - Assistente Financeiro",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(side="left", anchor="w")

        # Botões de ação rápida
        ctk.CTkButton(top_frame, text="📊 Análise Completa",
                      command=lambda: self.quick_ai_action("full_analysis"),
                      fg_color="#3498DB", hover_color="#2980B9").pack(side="right", padx=(10, 0))

        ctk.CTkButton(top_frame, text="💡 Dicas Personalizadas",
                      command=lambda: self.quick_ai_action("custom_tips"),
                      fg_color="#2ECC71", hover_color="#27AE60").pack(side="right", padx=(10, 0))

        ctk.CTkButton(top_frame, text="🛍️ Plano Desejos",
                      command=lambda: self.quick_ai_action("wishlist_plan"),
                      fg_color="#9B59B6", hover_color="#8E44AD").pack(side="right", padx=(10, 0))

        ctk.CTkButton(top_frame, text="🔍 Categorizar",
                      command=lambda: self.quick_ai_action("categorize_simple"),
                      fg_color="#E74C3C", hover_color="#C0392B").pack(side="right", padx=(10, 0))

        # Área de mensagens
        self.chat_container = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        self.chat_container.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")

        # Área de input
        input_frame = ctk.CTkFrame(tab, fg_color="transparent")
        input_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")
        input_frame.grid_columnconfigure(0, weight=1)

        self.chat_input = ctk.CTkEntry(input_frame, placeholder_text="Digite sua mensagem...")
        self.chat_input.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.chat_input.bind("<Return>", self.send_ai_message)

        # Botões de controle
        btn_frame = ctk.CTkFrame(input_frame, fg_color="transparent")
        btn_frame.grid(row=0, column=1, sticky="ew")

        ctk.CTkButton(btn_frame, text="Enviar", command=self.send_ai_message,
                      width=80).pack(side="left", padx=(0, 5))

        # Switch busca web
        ctk.CTkLabel(btn_frame, text="Busca Web:").pack(side="left", padx=(0, 5))
        self.switch_var = ctk.StringVar(value="off")
        self.chat_search_switch = ctk.CTkSwitch(btn_frame, text="", variable=self.switch_var,
                                                onvalue="on", offvalue="off",
                                                command=self.toggle_search_mode)
        self.chat_search_switch.pack(side="left", padx=(0, 5))

        ctk.CTkButton(btn_frame, text="🗑️ Limpar", command=self.clear_chat,
                      fg_color="transparent", border_width=1).pack(side="left", padx=(0, 5))

        ctk.CTkButton(btn_frame, text="💾 Exportar", command=self.export_chat,
                      fg_color="transparent", border_width=1).pack(side="left")

        # Inicializar
        self.chat_history = []
        self.chat_search_enabled = False
        self.display_welcome_message()

    def display_welcome_message(self):
        """Mensagem de boas-vindas MAIS COMPLETA"""
        status_icon = "🟢 ATIVADA" if self.chat_search_enabled else "⚪ DESLIGADA"
        status_text = "ATIVADA" if self.chat_search_enabled else "DESLIGADA"

        welcome_msg = f"""🤖 **ASSISTENTE FINANCEIRO PESSOAL - MF FINANCIER**

    💼 **CONECTADO AO SEU PLANEJADOR FINANCEIRO**

    🎯 **O QUE POSSO FAZER POR VOCÊ:**

    • **📊 Análise Financeira Completa** - Sua situação atual e projeções
    • **💸 Otimização de Gastos** - Identificar economia e cortes possíveis  
    • **🎯 Planejamento de Metas** - Lista de desejos e objetivos financeiros
    • **🔍 Categorização Inteligente** - Organizar transações automaticamente
    • **💡 Consultoria Personalizada** - Estratégias baseadas no seu perfil
    • **📈 Análise de Investimentos** - Sugestões de alocação e rentabilidade

    🛠️ **FUNCIONALIDADES TÉCNICAS:**

    • **IA Multimodelo** - Gemini Flash, Pro e Lite para cada tipo de pergunta
    • **Contexto em Tempo Real** - Acesso aos seus dados financeiros atualizados
    • **Histórico de Conversa** - Mantém contexto entre mensagens
    • **Exportação de Dados** - Salve suas análises em PDF/TXT

    🔧 **MODO DE USO RECOMENDADO:**

    1. Use **botões rápidos** para análises pré-configuradas
    2. **Descreva suas dúvidas** em linguagem natural
    3. **Solicite relatórios** específicos sobre qualquer aspecto
    4. **Peça simulações** e projeções financeiras

    ──────────────────────────────
    🌐 **PESQUISA WEB: {status_text} {status_icon}**

    📡 **Modo com Busca:** Dados externos (cotações, notícias, FIPE)
    ⚡ **Modo Rápido:** Análises internas (seus dados + conhecimento treinado)

    💡 **Dica:** Para cotações em tempo real, mantenha a busca **ATIVADA**"""

        self.display_message("Sistema", welcome_msg)

    def toggle_search_mode(self):
        """Toggle da busca web com verificação de configuração"""
        if self.switch_var.get() == "on":
            # Verificar se a chave premium está configurada
            if not self.gemini_ai.config.get('premium_tier', {}).get('gemini_api_key'):
                messagebox.showwarning("⚠️ Configuração Necessária",
                                       "Chave API premium não configurada!\n\n"
                                       "Acesse a aba 'Configurações' para:\n"
                                       "1. Configurar uma chave premium\n"
                                       "2. Ou entrar em contato pelo WhatsApp")
                self.switch_var.set("off")
                return

            msg = """🔍 **BUSCA WEB PREMIUM - CUSTOS REAIS**

    💰 **ESTIMATIVA DE CUSTOS:**
    • Chamada com busca: ~R$ 1,00 por consulta
    • Chamada normal: ~R$ 0,001 por consulta  
    • Custo 1000x maior com busca ativada

    🎯 **QUANDO VALE A PENA:**
    • Cotações em tempo real (Dólar, Ações)
    • Dados FIPE atualizados
    • Notícias financeiras do dia
    • Informações de mercado

    ⚡ **QUANDO NÃO PRECISA:**
    • Análises dos seus dados
    • Planejamento financeiro  
    • Categorização automática
    • Dicas de economia

    Deseja ativar a busca web premium?"""

            if messagebox.askyesno("Busca Web Premium", msg):
                self.chat_search_enabled = True
                self.display_message("Sistema",
                                     "🔍 **BUSCA WEB PREMIUM ATIVADA**\n\nAgora usando chave API premium para acesso a dados em tempo real.\n💸 Custo estimado: ~R$ 1,00 por consulta com busca")
            else:
                self.switch_var.set("off")
                self.chat_search_enabled = False
        else:
            self.chat_search_enabled = False
            self.display_message("Sistema",
                                 "⚡ **MODO ECONOMICO ATIVADO**\n\nUsando chave gratuita para análises rápidas e econômicas.\n💡 Custo estimado: ~R$ 0,001 por consulta")

    def send_ai_message(self, event=None):
        """Envia mensagem com auto-scroll durante a digitação"""
        message = self.chat_input.get().strip()
        if not message:
            return

        self.chat_input.delete(0, "end")
        self.display_message("Você", message)

        typing_indicator = self.show_typing_indicator()

        # Auto-scroll para o indicador de digitação
        self.chat_container._parent_canvas.yview_moveto(1.0)

        def ai_response():
            try:
                response = self.gemini_ai.generate_content(message, use_search=self.chat_search_enabled)
                self.after(0, lambda: self.hide_typing_indicator(typing_indicator))

                # Exibir resposta com auto-scroll progressivo
                self.display_message_with_scroll("Assistente", response)

            except Exception as e:
                self.after(0, lambda: self.hide_typing_indicator(typing_indicator))
                self.after(100, lambda: self.display_message("Erro", f"❌ Erro: {str(e)}"))

        threading.Thread(target=ai_response, daemon=True).start()

    def display_message_with_scroll(self, sender, message):
        """Exibe mensagem com auto-scroll progressivo"""
        # Primeiro exibe a mensagem
        msg_frame = self.display_message(sender, message)

        # Auto-scroll suave após exibir a mensagem completa
        self.after(100, lambda: self.chat_container._parent_canvas.yview_moveto(1.0))

    def display_message(self, sender, message):
        """Exibe mensagem com labels (não editáveis) e fonte MAIOR"""
        # Cores - Azul claro para usuário
        if sender == "Você":
            bg_color, text_color, alignment, icon = "#4A90E2", "#FFFFFF", "right", "👤"
        elif sender == "Sistema":
            bg_color, text_color, alignment, icon = "#2C3E50", "#BDC3C7", "left", "⚙️"
        elif sender == "Erro":
            bg_color, text_color, alignment, icon = "#E74C3C", "#FFFFFF", "left", "❌"
        else:
            bg_color, text_color, alignment, icon = "#34495E", "#ECF0F1", "left", "🤖"

        # Frame principal
        row_frame = ctk.CTkFrame(self.chat_container, fg_color="transparent")
        row_frame.pack(fill="x", pady=8)

        # Bubble container
        bubble = ctk.CTkFrame(row_frame, fg_color=bg_color, corner_radius=16)

        if alignment == "right":
            bubble.pack(side="right", padx=(100, 10))
        else:
            bubble.pack(side="left", padx=(10, 100))

        # Header com ícone e remetente
        header_frame = ctk.CTkFrame(bubble, fg_color="transparent")
        header_frame.pack(fill="x", padx=15, pady=(12, 8))

        ctk.CTkLabel(header_frame, text=f"{icon} {sender}",
                     font=ctk.CTkFont(size=13, weight="bold"),  # Fonte um pouco maior
                     text_color=text_color).pack(side="left")

        # Botão copiar MAIOR para assistente
        if sender == "Assistente":
            btn_copy = ctk.CTkButton(
                header_frame,
                text="📋 Copiar Resposta",
                width=120,  # Botão maior
                height=28,  # Altura maior
                font=ctk.CTkFont(size=11, weight="bold"),  # Fonte maior
                fg_color="transparent",
                hover_color="#465C7A",
                border_width=1,
                border_color="#7F8C8D",
                command=lambda: self.copy_to_clipboard(message.replace("**", ""))
            )
            btn_copy.pack(side="right", padx=(5, 0))

        # Área de conteúdo com labels (NÃO EDITÁVEIS) e fonte MAIOR
        content_frame = ctk.CTkFrame(bubble, fg_color="transparent")
        content_frame.pack(fill="x", padx=15, pady=(0, 12))

        # Processar o texto e criar labels para cada linha/parte
        lines = message.split('\n')
        for i, line in enumerate(lines):
            if not line.strip():
                # Linha vazia - adicionar espaço
                ctk.CTkLabel(content_frame, text="", height=8).pack(pady=2)  # Mais espaço
                continue

            # Processar negritos na linha
            parts = self.parse_bold_text(line)

            # Frame para esta linha
            line_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
            line_frame.pack(fill="x", pady=2)  # Mais espaçamento

            col = 0
            for part in parts:
                if part['bold']:
                    # Texto em negrito com fonte MAIOR
                    label = ctk.CTkLabel(
                        line_frame,
                        text=part['text'],
                        font=ctk.CTkFont(size=15, weight="bold"),  # Fonte maior
                        text_color=text_color,
                        justify="left"
                    )
                else:
                    # Texto normal com fonte MAIOR
                    label = ctk.CTkLabel(
                        line_frame,
                        text=part['text'],
                        font=ctk.CTkFont(size=15),  # Fonte maior
                        text_color=text_color,
                        justify="left"
                    )

                label.grid(row=0, column=col, sticky="w", padx=(0, 3))
                col += 1

        # Auto-scroll para a nova mensagem
        self.after(50, lambda: self.chat_container._parent_canvas.yview_moveto(1.0))

        return row_frame

    def parse_bold_text(self, text):
        """Divide o texto em partes normais e em negrito"""
        import re
        parts = []

        # Encontrar todas as ocorrências de **texto**
        matches = list(re.finditer(r'\*\*(.*?)\*\*', text))

        if not matches:
            # Sem negritos
            parts.append({'text': text, 'bold': False})
            return parts

        # Adicionar parte antes do primeiro negrito
        if matches[0].start() > 0:
            parts.append({'text': text[:matches[0].start()], 'bold': False})

        # Adicionar partes negritas e normais
        for i, match in enumerate(matches):
            # Texto negrito
            parts.append({'text': match.group(1), 'bold': True})

            # Texto normal após este negrito
            next_start = match.end()
            if i < len(matches) - 1:
                # Há mais negritos pela frente
                parts.append({'text': text[next_start:matches[i + 1].start()], 'bold': False})
            else:
                # Último negrito - adicionar texto restante
                if next_start < len(text):
                    parts.append({'text': text[next_start:], 'bold': False})

        return parts

    def show_typing_indicator(self):
        """Mostra indicador de digitação com auto-scroll"""
        typing_frame = ctk.CTkFrame(self.chat_container, fg_color="transparent")
        typing_frame.pack(fill="x", padx=5, pady=8)

        content_frame = ctk.CTkFrame(typing_frame, fg_color="#34495E", corner_radius=16)
        content_frame.grid(row=0, column=0, sticky="w", padx=10)

        ctk.CTkLabel(content_frame, text="💭 Assistente está digitando...",
                     font=ctk.CTkFont(size=14),  # Fonte maior
                     text_color="#BDC3C7").pack(padx=20, pady=12)

        # Auto-scroll para o indicador
        self.chat_container._parent_canvas.yview_moveto(1.0)

        return typing_frame

    def hide_typing_indicator(self, typing_frame):
        """Remove indicador de digitação"""
        if typing_frame and typing_frame.winfo_exists():
            typing_frame.destroy()

    def export_chat(self):
        """Exporta conversa para arquivo de texto"""
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Arquivos de texto", "*.txt"), ("Todos os arquivos", "*.*")],
            title="Exportar conversa do chat"
        )

        if filename:
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write("=" * 70 + "\n")
                    f.write(f"CONVERSA DO ASSISTENTE FINANCEIRO - MF FINANCIER\n")
                    f.write(f"Exportado em: {datetime.now().strftime('%d/%m/%Y às %H:%M')}\n")
                    f.write("=" * 70 + "\n\n")

                    # Coletar todas as mensagens do chat
                    for widget in self.chat_container.winfo_children():
                        try:
                            # Extrair texto dos labels dentro do widget
                            text_parts = []

                            def extract_text_elements(w):
                                if isinstance(w, ctk.CTkLabel):
                                    text = w.cget("text")
                                    if text and text.strip():
                                        text_parts.append(text.strip())
                                for child in w.winfo_children():
                                    extract_text_elements(child)

                            extract_text_elements(widget)

                            if text_parts:
                                # Juntar partes e escrever no arquivo
                                full_text = " ".join(text_parts)
                                f.write(f"{full_text}\n")
                                f.write("-" * 50 + "\n")

                        except Exception as e:
                            continue

                messagebox.showinfo("✅ Exportação Concluída",
                                    f"Conversa exportada com sucesso!\n\nArquivo: {filename}")

            except Exception as e:
                messagebox.showerror("❌ Erro na Exportação",
                                     f"Não foi possível exportar a conversa:\n{str(e)}")

    def get_full_financial_context(self):
        """Coleta dados financeiros completos para contexto da IA"""
        conn = get_conn()
        context = {}

        try:
            # 1. Saldo das contas
            accounts = get_accounts_with_balance(conn, self.username)
            context['accounts'] = [
                {
                    'name': acc['name'],
                    'type': acc['type'],
                    'balance': acc['Saldo'],
                    'institution': acc['institution']
                }
                for acc in accounts
            ]

            # 2. Transações recentes (últimos 30 dias)
            thirty_days_ago = (date.today() - timedelta(days=30)).isoformat()
            today_str = date.today().isoformat()

            recent_tx = conn.execute("""
                SELECT t.posted_date, t.description, t.amount, a.name as account_name, c.name as category_name
                FROM transactions t
                JOIN accounts a ON t.account_id = a.id
                LEFT JOIN categories c ON t.category_id = c.id
                WHERE t.posted_date BETWEEN ? AND ? AND a.Usuario = ?
                ORDER BY t.posted_date DESC
                LIMIT 100
            """, (thirty_days_ago, today_str, self.username)).fetchall()

            context['recent_transactions'] = [
                {
                    'date': tx['posted_date'],
                    'description': tx['description'],
                    'amount': tx['amount'],
                    'account': tx['account_name'],
                    'category': tx['category_name']
                }
                for tx in recent_tx
            ]

            # 3. Gastos por categoria (últimos 30 dias)
            expenses_by_cat = get_expenses_by_category(conn, thirty_days_ago, today_str, self.username)
            context['expenses_by_category'] = [
                {'category': row['category_name'], 'total': row['total']}
                for row in expenses_by_cat
            ]

            # 4. Contas a vencer (próximos 30 dias)
            next_30_days = (date.today() + timedelta(days=30)).isoformat()

            installments = conn.execute("""
                SELECT description, due_date, amount, account_name
                FROM installments i
                JOIN accounts a ON i.account_id = a.id
                WHERE i.is_paid = 0 AND i.due_date BETWEEN ? AND ? AND i.Usuario = ?
                ORDER BY i.due_date
            """, (date.today().isoformat(), next_30_days, self.username)).fetchall()

            context['due_bills'] = [
                {
                    'description': inst['description'],
                    'due_date': inst['due_date'],
                    'amount': inst['amount'],
                    'account': inst['account_name']
                }
                for inst in installments
            ]

            # 5. Lista de desejos
            wishlist = conn.execute("""
                SELECT title, target_amount, priority, due_date, status
                FROM wishlist 
                WHERE Usuario = ? AND status != 'concluído'
                ORDER BY priority, due_date
            """, (self.username,)).fetchall()

            context['wishlist'] = [
                {
                    'title': item['title'],
                    'target_amount': item['target_amount'],
                    'priority': item['priority'],
                    'due_date': item['due_date'],
                    'status': item['status']
                }
                for item in wishlist
            ]

            # 6. Orçamentos do mês atual
            current_month = date.today().strftime('%Y-%m')
            budgets = get_budgets_summary(conn, current_month, self.username)
            context['budgets'] = [
                {
                    'category': budget['category_name'],
                    'budgeted': budget['orcado'],
                    'spent': budget['gasto']
                }
                for budget in budgets
            ]

        except Exception as e:
            print(f"Erro ao coletar contexto financeiro: {e}")
            context['error'] = str(e)
        finally:
            conn.close()

        return context

    # MANTER AS OUTRAS FUNÇÕES
    def quick_ai_action(self, action):
        """Executa ações rápidas da IA"""
        if action == "categorize_simple":
            self.run_auto_categorization()
            return

        # Para outras ações, usar IA com contexto
        self.display_message("Sistema", "🔄 Analisando todo seu contexto financeiro... Aguarde.")

        context_data = self.get_full_financial_context()

        prompt = ""
        user_msg = ""

        if action == "wishlist_plan":
            user_msg = "Como posso comprar o que está na minha lista de desejos?"
            prompt = f"""
            Atue como um consultor financeiro.

            DADOS DO USUÁRIO:
            {context_data}

            TAREFA:
            1. Liste os itens da 'Lista de Desejos' por prioridade.
            2. Analise o fluxo de caixa.
            3. Crie um plano realista de economia.
            4. Sugira cortes em gastos.
            5. Dê dicas de como buscar ofertas.
            """

        elif action == "full_analysis":
            user_msg = "Faça uma análise completa dos meus gastos e prioridades."
            prompt = f"""
            Atue como um auditor financeiro.

            DADOS DO USUÁRIO:
            {context_data}

            TAREFA:
            1. Analise gastos por categoria.
            2. Identifique onde o dinheiro está vazando.
            3. Analise comprometimento da renda.
            4. Verifique cartões de crédito.
            5. Dê 3 ações práticas.
            """

        elif action == "custom_tips":
            user_msg = "Dicas financeiras baseadas nos meus dados."
            prompt = f"""
            Atue como um mentor financeiro.

            DADOS DO USUÁRIO:
            {context_data}

            TAREFA:
            1. Trace o perfil financeiro.
            2. Sugira estratégias.
            3. Relacione economia com objetivos.
            4. Dê dicas específicas.
            """

        self.display_message("Você", user_msg)

        def run_thread():
            response = self.gemini_ai.generate_content(prompt)
            self.after(0, lambda: self.display_message("Consultor IA", response))

        threading.Thread(target=run_thread, daemon=True).start()

    def clear_chat(self):
        """Limpa todo o histórico do chat"""
        if messagebox.askyesno("Limpar Chat", "Tem certeza que deseja limpar todo o histórico do chat?"):
            for child in self.chat_container.winfo_children():
                child.destroy()
            self.chat_history = []
            self.gemini_ai.clear_conversation_history()
            self.display_welcome_message()

    def copy_to_clipboard(self, text):
        """Copia texto para a área de transferência com feedback"""
        self.clipboard_clear()
        self.clipboard_append(text)

        # Feedback visual
        toast = ctk.CTkFrame(self.chat_container, fg_color="#2ECC71", corner_radius=10)
        toast.pack(pady=5)
        ctk.CTkLabel(toast, text="✅ Texto copiado para a área de transferência!",
                     text_color="#FFFFFF",
                     font=ctk.CTkFont(size=12, weight="bold")).pack(padx=15, pady=8)

        # Remover após 2 segundos
        self.after(2000, lambda: toast.destroy() if toast.winfo_exists() else None)

    # ===== Importar =====
    def build_import(self):
        tab = self.tabs["Importar"]
        for w in tab.winfo_children(): w.destroy()

        title = ctk.CTkLabel(tab, text="Importar Extratos",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(padx=10, pady=(0, 10), anchor="w")

        # --- BOTÕES DE IMPORTAÇÃO (Restaurados conforme seu pedido) ---
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(padx=10, pady=10, fill="x")

        ctk.CTkButton(row, text="BB (CSV - Extrato)", command=lambda: self.run_import_csv(
            import_bb_csv, "Selecione CSV do Banco do Brasil", [("CSV", "*.csv"), ("Todos", "*.*")])
                      ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(row, text="BB (TXT - Fatura)", command=lambda: self.run_import_csv(
            import_bb_txt, "Selecione TXT da Fatura BB", [("TXT", "*.txt"), ("Todos", "*.*")])
                      ).pack(side="left", padx=10)

        ctk.CTkButton(row, text="Nubank (CSV - Extrato/Fatura)", command=lambda: self.run_import_csv(
            import_nu_csv, "Selecione CSV do Nubank", [("CSV", "*.csv"), ("Todos", "*.*")])
                      ).pack(side="left", padx=10)

        # Botão PDF com Aviso
        def pdf_with_warning():
            response = messagebox.askyesno(
                "Aviso - Importação PDF",
                "A importação de PDF pode não ser 100% precisa devido à variação nos formatos.\n\n" +
                "Recomendamos usar arquivos TXT/CSV quando disponível.\n\n" +
                "Deseja continuar mesmo assim?"
            )
            if response:
                self.run_import_pdf()

        ctk.CTkButton(row, text="Fatura PDF (Genérico/Will)", command=pdf_with_warning,
                      fg_color=COLOR_WARN, hover_color="#E67E22").pack(side="left", padx=10)

        # --- FRAME DE INFORMAÇÕES (Restaurado) ---
        info_frame = ctk.CTkFrame(tab, fg_color="transparent")
        info_frame.pack(padx=10, pady=5, fill="x")

        ctk.CTkLabel(info_frame,
                     text="💡 RECOMENDADO: Use arquivos TXT das faturas BB para melhor precisão na importação",
                     font=ctk.CTkFont(size=12),
                     text_color=COLOR_INCOME).pack(anchor="w")

        ctk.CTkLabel(info_frame,
                     text="⚠️ PDF: Formato variável pode gerar inconsistências. Use como alternativa quando TXT/CSV não estiver disponível",
                     font=ctk.CTkFont(size=12),
                     text_color=COLOR_WARN).pack(anchor="w", pady=(5, 0))

        # --- FERRAMENTAS DE SEGURANÇA (Adicionadas ABAIXO dos botões originais) ---
        tools_frame = ctk.CTkFrame(tab, fg_color="transparent")
        tools_frame.pack(padx=10, pady=10, fill="x")

        ctk.CTkLabel(tools_frame, text="Ferramentas Administrativas:", font=ctk.CTkFont(weight="bold", size=12)).pack(
            anchor="w", pady=(0, 5))

        btn_tools_row = ctk.CTkFrame(tools_frame, fg_color="transparent")
        btn_tools_row.pack(fill="x")

        ctk.CTkButton(btn_tools_row, text="↩ Reverter Última Importação",
                      fg_color="#D35400", hover_color="#A04000",
                      command=self.revert_last_import).pack(side="left", padx=(0, 10))

        ctk.CTkButton(btn_tools_row, text="🗑️ Exclusão em Massa",
                      fg_color=COLOR_EXPENSE, hover_color="#C0392B",
                      command=self.open_mass_delete_tool).pack(side="left", padx=10)

        # Botão de Debug (Restaurado)
        ctk.CTkButton(btn_tools_row, text="🔧 CORRIGIR DATAS TXT",
                      command=self.fix_imported_dates,
                      fg_color="#7F8C8D", hover_color="#626567").pack(side="left", padx=10)

        # Log
        self.imp_log = ctk.CTkTextbox(tab, height=200, font=ctk.CTkFont(family="monospace"))
        self.imp_log.pack(padx=10, pady=10, fill="both", expand=True)

    def fix_imported_dates(self):
        """Corrige as datas das transações importadas do TXT para o período correto"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("Correção de Datas TXT")
        self.editor_window.geometry("400x300")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)

        form = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        form.pack(padx=20, pady=20, fill="both", expand=True)

        ctk.CTkLabel(form, text="Corrigir Datas de Transações TXT",
                     font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(0, 20))

        ctk.CTkLabel(form, text="Mês de Referência (MM):").pack(anchor="w", pady=(0, 5))
        month_entry = ctk.CTkEntry(form, placeholder_text="Ex: 11")
        month_entry.pack(fill="x", pady=(0, 10))
        month_entry.insert(0, "11")  # Novembro como padrão

        ctk.CTkLabel(form, text="Ano de Referência (AAAA):").pack(anchor="w", pady=(0, 5))
        year_entry = ctk.CTkEntry(form, placeholder_text="Ex: 2025")
        year_entry.pack(fill="x", pady=(0, 20))
        year_entry.insert(0, "2025")  # Ano atual como padrão

        def apply_correction():
            try:
                target_month = month_entry.get().strip().zfill(2)
                target_year = year_entry.get().strip()

                if not target_month or not target_year:
                    messagebox.showwarning("Atenção", "Informe mês e ano.", parent=self.editor_window)
                    return

                if len(target_month) != 2 or len(target_year) != 4:
                    messagebox.showwarning("Atenção", "Formato inválido. Use MM e AAAA.", parent=self.editor_window)
                    return

                conn = get_conn()

                # Encontrar transações importadas recentemente do TXT
                recent_tx = conn.execute("""
                    SELECT id, posted_date, description 
                    FROM transactions 
                    WHERE imported_from LIKE '%.txt' 
                    AND Usuario = ?
                    ORDER BY posted_date
                """, (self.username,)).fetchall()

                if not recent_tx:
                    messagebox.showinfo("Info", "Nenhuma transação recente do TXT encontrada.",
                                        parent=self.editor_window)
                    conn.close()
                    return

                corrected = 0
                for tx in recent_tx:
                    old_date = tx['posted_date']
                    # Manter o dia, mudar mês/ano
                    new_date = f"{target_year}-{target_month}-{old_date[8:10]}"

                    conn.execute("""
                        UPDATE transactions 
                        SET posted_date = ? 
                        WHERE id = ? AND Usuario = ?
                    """, (new_date, tx['id'], self.username))
                    corrected += 1

                conn.commit()
                conn.close()

                messagebox.showinfo("Sucesso",
                                    f"Datas de {corrected} transações corrigidas para {target_month}/{target_year}.",
                                    parent=self.editor_window)

                self.editor_window.destroy()
                self.refresh_all()

            except Exception as e:
                messagebox.showerror("Erro", f"Falha ao corrigir datas: {e}", parent=self.editor_window)

        ctk.CTkButton(form, text="Aplicar Correção", command=apply_correction).pack(fill="x", pady=10)

    def log_import(self, msg):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.imp_log.insert("end", f"[{now}] {msg}\n");
        self.imp_log.see("end")

    def run_import_csv(self, import_func, title, filetypes):
        path = filedialog.askopenfilename(title=title, filetypes=filetypes)
        if not path: return

        # Log informativo
        if import_func.__name__ == "import_bb_txt":
            self.log_import("ℹ️ Iniciando importação de TXT do BB...")
        elif import_func.__name__ == "import_generic_pdf":
            self.log_import("⚠️ Importação PDF: Resultados podem variar conforme o formato do arquivo")

        self.ask_import_account(path, import_func)

    def format_date(self, event=None):
        """Aplica máscara DD/MM/AAAA nos campos de data"""
        # Esta função já existe, apenas certificar-se de que está disponível
        pass

    def run_import_pdf(self):
        if not HAS_PYPDF2:
            self.log_import("ERRO: PyPDF2 não está instalado. execute 'pip install pypdf2'")
            messagebox.showerror("Erro", "A biblioteca 'PyPDF2' é necessária para ler PDFs.")
            return
        path = filedialog.askopenfilename(title="Selecione a Fatura PDF",
                                          filetypes=[("PDF", "*.pdf"), ("Todos", "*.*")])
        if not path: return
        self.ask_import_account(path, import_generic_pdf)

    def ask_import_account(self, path, import_func):
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus();
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("Selecionar Conta")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)
        self.editor_window.geometry("400x250")

        conn = get_conn()
        all_accounts = get_accounts_with_balance_cached(conn, self.username)
        account_map = {acc['name']: (acc['id'], acc['type']) for acc in all_accounts}
        conn.close()

        if not account_map:
            messagebox.showerror("Erro", "Nenhuma conta cadastrada. Crie uma conta na aba 'Contas' primeiro.",
                                 parent=self.editor_window)
            self.editor_window.destroy();
            return

        form = ctk.CTkFrame(self.editor_window, fg_color="transparent");
        form.pack(padx=20, pady=20, fill="both", expand=True)

        ctk.CTkLabel(form, text="Para qual conta você deseja importar este arquivo?").pack(anchor="w", padx=5,
                                                                                           pady=(0, 5))

        def on_account_select(selected_name):
            _id, acc_type = account_map[selected_name]
            if acc_type == 'cartão_credito':
                chk_invert.pack(pady=10, anchor='w', padx=5)
                invert_var.set(True)
            else:
                chk_invert.pack_forget()
                invert_var.set(False)

        cmb_acc = ctk.CTkOptionMenu(form, values=list(account_map.keys()), command=on_account_select)
        cmb_acc.pack(fill="x", padx=5, pady=5)

        invert_var = ctk.BooleanVar(value=False)
        chk_invert = ctk.CTkCheckBox(form, text="Inverter valores (p/ faturas com despesas positivas)",
                                     variable=invert_var, onvalue=True, offvalue=False)

        on_account_select(cmb_acc.get())

        def on_confirm():
            try:
                selected_name = cmb_acc.get()
                account_id, account_type = account_map[selected_name]
                should_invert = invert_var.get()

                self.editor_window.destroy();
                self.editor_window = None

                ins, skip, status = import_func(path, account_id, account_type, should_invert, self.username)

                self.log_import(
                    f"Arquivo: {os.path.basename(path)} (Conta: {selected_name}) | Status: {status} | Importados: {ins} | Ignorados: {skip}")
                if ins > 0:
                    self.refresh_all()
            except Exception as e:
                self.log_import(f"ERRO: {os.path.basename(path)} | {e}")
                messagebox.showerror("Erro na Importação", f"Ocorreu um erro: {e}")
            finally:
                if self.editor_window: self.editor_window.destroy()
                self.editor_window = None

        ctk.CTkButton(form, text="Confirmar Importação", command=on_confirm).pack(fill="x", padx=5, pady=20)

    # ===== Categorias =====
    def build_categories(self):
        tab = self.tabs["Categorias/Tipos"]
        for w in tab.winfo_children(): w.destroy()

        title = ctk.CTkLabel(tab, text="Categorias e Tipos",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.grid(row=0, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="w")

        exp_frame = ctk.CTkFrame(tab)
        exp_frame.grid(row=1, column=0, padx=(10, 5), pady=10, sticky="nsew")
        tab.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(exp_frame, text="Tipos de Despesa",
                     font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=16, weight="bold")).pack(padx=15, pady=15,
                                                                                                anchor="w")
        pane = ctk.CTkFrame(exp_frame, fg_color="transparent");
        pane.pack(padx=15, pady=5, fill="x")
        self.ent_exp_type = ctk.CTkEntry(pane, placeholder_text="Nome do tipo (ex.: Essencial)")
        self.ent_exp_type.pack(side="left", padx=(0, 6), fill="x", expand=True)
        self.cmb_priority = ctk.CTkOptionMenu(pane, values=["1", "2", "3", "4", "5"], width=60);
        self.cmb_priority.set("3");
        self.cmb_priority.pack(side="left", padx=6)
        ctk.CTkButton(pane, text="Adicionar", command=self.add_expense_type, width=100).pack(side="left", padx=6)

        self.style = ttk.Style()
        self.style.theme_use("default")
        self.style.configure("Treeview",
                             background="#2b2b2b",
                             foreground="white",
                             fieldbackground="#2b2b2b",
                             borderwidth=0,
                             rowheight=30,  # Aumentado para melhor legibilidade
                             font=(FONT_FAMILY_PRIMARY, FONT_SIZE_SM))  # Fonte melhorada

        self.style.map('Treeview', background=[('selected', '#347083')])
        self.style.configure("Treeview.Heading",
                             background="#565b5e",
                             foreground="white",
                             relief="flat",
                             font=(FONT_FAMILY_PRIMARY, FONT_SIZE_SM, FONT_WEIGHT_BOLD))  # Fonte do cabeçalho

        self.style.map("Treeview.Heading", background=[('active', '#6c7174')])

        self.tree_exp = ttk.Treeview(exp_frame, columns=("Tipo", "Prioridade"), show="headings", height=8,
                                     style="Treeview")
        self.tree_exp.heading("Tipo", text="Tipo");
        self.tree_exp.heading("Prioridade", text="Prioridade")
        self.tree_exp.column("Tipo", width=300, anchor="w");
        self.tree_exp.column("Prioridade", width=120, anchor="center")
        self.tree_exp.pack(padx=15, pady=10, fill="x", expand=True)

        inc_frame = ctk.CTkFrame(tab)
        inc_frame.grid(row=1, column=1, padx=(5, 10), pady=10, sticky="nsew")
        tab.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(inc_frame, text="Tipos de Entrada",
                     font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=16, weight="bold")).pack(padx=15, pady=15,
                                                                                                anchor="w")
        pane2 = ctk.CTkFrame(inc_frame, fg_color="transparent");
        pane2.pack(padx=15, pady=5, fill="x")
        self.ent_inc_type = ctk.CTkEntry(pane2, placeholder_text="Nome do tipo (ex.: Salário)")
        self.ent_inc_type.pack(side="left", padx=(0, 6), fill="x", expand=True)
        ctk.CTkButton(pane2, text="Adicionar", command=self.add_income_type, width=100).pack(side="left", padx=6)

        self.tree_inc = ttk.Treeview(inc_frame, columns=("Tipo",), show="headings", height=8, style="Treeview")
        self.tree_inc.heading("Tipo", text="Tipo");
        self.tree_inc.column("Tipo", width=300, anchor="w")
        self.tree_inc.pack(padx=15, pady=10, fill="x", expand=True)

        tab.grid_rowconfigure(1, weight=1)
        self.load_types()

    def build_categories_manager(self):
        """Aba de Categorias e Tipos - COM EDIÇÃO"""
        tab = self.tabs["Categorias/Tipos"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        # Variáveis de Estado para Edição (None = Modo Criação)
        self.editing_exp_type_id = None
        self.editing_inc_type_id = None
        self.editing_cat_id = None

        title = ctk.CTkLabel(tab, text="Categorias e Tipos",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="w")

        main_container = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        main_container.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        main_container.grid_columnconfigure(0, weight=1)

        # ==================================================
        # 1. TIPOS DE DESPESA
        # ==================================================
        exp_frame = ctk.CTkFrame(main_container, fg_color="transparent")
        exp_frame.pack(fill="x", padx=5, pady=10)
        exp_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(exp_frame, text="Tipos de Despesa / Prioridades", font=ctk.CTkFont(weight="bold", size=16)).pack(
            anchor="w", padx=10, pady=5)

        form_exp = ctk.CTkFrame(exp_frame, fg_color="transparent")
        form_exp.pack(fill="x", padx=10, pady=5)

        self.ent_exp_type = ctk.CTkEntry(form_exp, placeholder_text="Nome (ex.: Essencial)")
        self.ent_exp_type.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ctk.CTkLabel(form_exp, text="Prio:").pack(side="left")
        self.cmb_priority = ctk.CTkOptionMenu(form_exp, values=["1", "2", "3", "4", "5"], width=60)
        self.cmb_priority.set("3")
        self.cmb_priority.pack(side="left", padx=(5, 10))

        # Botões de Ação
        self.btn_save_exp = ctk.CTkButton(form_exp, text="Adicionar", command=self.save_expense_type, width=100)
        self.btn_save_exp.pack(side="left")

        self.btn_cancel_exp = ctk.CTkButton(form_exp, text="✖", width=30, fg_color="transparent", border_width=1,
                                            command=self.clear_exp_form)
        self.btn_cancel_exp.pack(side="left", padx=5)

        self.expense_types_frame = ctk.CTkFrame(exp_frame)
        self.expense_types_frame.pack(fill="x", padx=10, pady=10)

        # ==================================================
        # 2. TIPOS DE RECEITA
        # ==================================================
        inc_frame = ctk.CTkFrame(main_container, fg_color="transparent")
        inc_frame.pack(fill="x", padx=5, pady=10)
        inc_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(inc_frame, text="Tipos de Receita", font=ctk.CTkFont(weight="bold", size=16)).pack(anchor="w",
                                                                                                        padx=10, pady=5)

        form_inc = ctk.CTkFrame(inc_frame, fg_color="transparent")
        form_inc.pack(fill="x", padx=10, pady=5)

        self.ent_inc_type = ctk.CTkEntry(form_inc, placeholder_text="Nome (ex.: Salário)")
        self.ent_inc_type.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.btn_save_inc = ctk.CTkButton(form_inc, text="Adicionar", command=self.save_income_type, width=100)
        self.btn_save_inc.pack(side="left")

        self.btn_cancel_inc = ctk.CTkButton(form_inc, text="✖", width=30, fg_color="transparent", border_width=1,
                                            command=self.clear_inc_form)
        self.btn_cancel_inc.pack(side="left", padx=5)

        self.income_types_frame = ctk.CTkFrame(inc_frame)
        self.income_types_frame.pack(fill="x", padx=10, pady=10)

        # ==================================================
        # 3. CATEGORIAS
        # ==================================================
        cat_frame = ctk.CTkFrame(main_container, fg_color="transparent")
        cat_frame.pack(fill="x", padx=5, pady=10)
        cat_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(cat_frame, text="Categorias", font=ctk.CTkFont(weight="bold", size=16)).pack(anchor="w", padx=10,
                                                                                                  pady=5)

        form_cat = ctk.CTkFrame(cat_frame, fg_color="transparent")
        form_cat.pack(fill="x", padx=10, pady=5)

        self.ent_cat_name = ctk.CTkEntry(form_cat, placeholder_text="Nome da Categoria")
        self.ent_cat_name.pack(side="left", fill="x", expand=True, padx=(0, 10))

        self.cmb_cat_kind = ctk.CTkOptionMenu(form_cat, values=["Despesa", "Receita", "Transferência", "Outros"],
                                              width=110)
        self.cmb_cat_kind.set("Despesa")
        self.cmb_cat_kind.pack(side="left", padx=(0, 10))

        self.cmb_parent_cat = ctk.CTkOptionMenu(form_cat, values=["Nenhuma"], width=110)
        self.cmb_parent_cat.pack(side="left", padx=(0, 10))

        self.btn_save_cat = ctk.CTkButton(form_cat, text="Adicionar", command=self.save_category, width=100)
        self.btn_save_cat.pack(side="left")

        self.btn_cancel_cat = ctk.CTkButton(form_cat, text="✖", width=30, fg_color="transparent", border_width=1,
                                            command=self.clear_cat_form)
        self.btn_cancel_cat.pack(side="left", padx=5)

        self.categories_frame = ctk.CTkFrame(cat_frame)
        self.categories_frame.pack(fill="x", padx=10, pady=10)

        self.load_categories()

    def load_categories(self):
        """Carrega listas com botão de editar"""
        for w in self.expense_types_frame.winfo_children(): w.destroy()
        for w in self.income_types_frame.winfo_children(): w.destroy()
        for w in self.categories_frame.winfo_children(): w.destroy()

        conn = get_conn()

        # --- TIPOS DE DESPESA ---
        try:
            exp_types = conn.execute(
                "SELECT id, name, priority FROM expense_types WHERE Usuario = ? ORDER BY priority, name",
                (self.username,)).fetchall()
        except:
            exp_types = []

        if not exp_types:
            ctk.CTkLabel(self.expense_types_frame, text="Nenhum tipo cadastrado.", text_color="gray").pack(pady=5)
        else:
            for et in exp_types:
                row = ctk.CTkFrame(self.expense_types_frame)
                row.pack(fill="x", pady=2, padx=5)
                ctk.CTkLabel(row, text=f"{et['name']} (Prio: {et['priority']})", font=ctk.CTkFont(size=12)).pack(
                    side="left", padx=10)

                # Botões
                ctk.CTkButton(row, text="🗑️", width=30, height=24, fg_color="transparent", hover_color=COLOR_EXPENSE,
                              command=lambda id=et['id']: self.delete_expense_type(id)).pack(side="right", padx=2)
                ctk.CTkButton(row, text="✏️", width=30, height=24, fg_color="transparent", border_width=1,
                              command=lambda item=et: self.prepare_edit_exp(item)).pack(side="right", padx=2)

        # --- TIPOS DE RECEITA ---
        try:
            inc_types = conn.execute("SELECT id, name FROM income_types WHERE Usuario = ? ORDER BY name",
                                     (self.username,)).fetchall()
        except:
            inc_types = []

        if not inc_types:
            ctk.CTkLabel(self.income_types_frame, text="Nenhum tipo cadastrado.", text_color="gray").pack(pady=5)
        else:
            for it in inc_types:
                row = ctk.CTkFrame(self.income_types_frame)
                row.pack(fill="x", pady=2, padx=5)
                ctk.CTkLabel(row, text=it['name'], font=ctk.CTkFont(size=12)).pack(side="left", padx=10)

                ctk.CTkButton(row, text="🗑️", width=30, height=24, fg_color="transparent", hover_color=COLOR_EXPENSE,
                              command=lambda id=it['id']: self.delete_income_type(id)).pack(side="right", padx=2)
                ctk.CTkButton(row, text="✏️", width=30, height=24, fg_color="transparent", border_width=1,
                              command=lambda item=it: self.prepare_edit_inc(item)).pack(side="right", padx=2)

        # --- CATEGORIAS ---
        cats = conn.execute("""
            SELECT c.id, c.name, c.kind, p.name as parent_name, p.id as parent_id
            FROM categories c 
            LEFT JOIN categories p ON c.parent_id = p.id
            WHERE c.Usuario = ? ORDER BY c.kind, c.name
        """, (self.username,)).fetchall()

        parent_list = ["Nenhuma"] + [c['name'] for c in cats if c['kind'] == 'expense']
        self.cmb_parent_cat.configure(values=parent_list)

        if not cats:
            ctk.CTkLabel(self.categories_frame, text="Nenhuma categoria cadastrada.", text_color="gray").pack(pady=5)
        else:
            for c in cats:
                row = ctk.CTkFrame(self.categories_frame)
                row.pack(fill="x", pady=2, padx=5)

                kind_map = {'expense': 'Despesa', 'income': 'Receita', 'transfer': 'Transferência', 'unknown': 'Outros'}
                kind_pt = kind_map.get(c['kind'], c['kind'])
                kind_color = {
                    'expense': COLOR_EXPENSE, 'income': COLOR_INCOME, 'transfer': COLOR_NEUTRAL
                }.get(c['kind'], "gray")

                display_name = c['name']
                if c['parent_name']: display_name += f" (Sub de: {c['parent_name']})"

                ctk.CTkLabel(row, text=display_name, font=ctk.CTkFont(size=12, weight="bold")).pack(side="left",
                                                                                                    padx=10)
                ctk.CTkLabel(row, text=kind_pt, text_color=kind_color, font=ctk.CTkFont(size=11)).pack(side="left",
                                                                                                       padx=10)

                ctk.CTkButton(row, text="🗑️", width=30, height=24, fg_color="transparent", hover_color=COLOR_EXPENSE,
                              command=lambda id=c['id']: self.delete_category_by_id(id)).pack(side="right", padx=2)
                ctk.CTkButton(row, text="✏️", width=30, height=24, fg_color="transparent", border_width=1,
                              command=lambda item=c: self.prepare_edit_cat(item)).pack(side="right", padx=2)

        conn.close()

    def add_category(self):
        """Adiciona uma nova categoria"""
        name = self.ent_cat_name.get().strip()

        # Mapeia do Português (Combo) para Inglês (Banco de Dados)
        kind_map = {
            "Despesa": "expense",
            "Receita": "income",
            "Transferência": "transfer",
            "Outros": "unknown"
        }
        kind_pt = self.cmb_cat_kind.get()
        kind = kind_map.get(kind_pt, "unknown")

        parent_name = self.cmb_parent_cat.get()

        if not name:
            messagebox.showwarning("Atenção", "Digite o nome da categoria.")
            return

        conn = get_conn()
        try:
            parent_id = None
            # Se escolheu uma categoria pai, busca o ID dela
            if parent_name != "Nenhuma":
                res = conn.execute("SELECT id FROM categories WHERE name=? AND Usuario=?",
                                   (parent_name, self.username)).fetchone()
                if res:
                    parent_id = res['id']

            conn.execute("INSERT INTO categories(name, parent_id, kind, Usuario) VALUES (?,?,?,?)",
                         (name, parent_id, kind, self.username))
            conn.commit()

            # Limpa campos e recarrega
            self.ent_cat_name.delete(0, "end")
            self.cmb_cat_kind.set("Despesa")
            self.cmb_parent_cat.set("Nenhuma")
            self.load_categories()

        except sqlite3.IntegrityError:
            messagebox.showwarning("Erro", "Já existe uma categoria com este nome.")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao adicionar categoria: {e}")
        finally:
            conn.close()

    def on_category_select(self, event):
        """Quando uma categoria é selecionada na lista"""
        selection = self.tree_categories.selection()
        if not selection:
            return

        item = self.tree_categories.item(selection[0])
        values = item['values']

        # Preenche o formulário com os dados para edição
        self.new_cat_name.delete(0, "end")
        self.new_cat_name.insert(0, values[1])

        # Mapeia o tipo de volta para português
        type_map_reverse = {
            "Despesa": "Despesa",
            "Receita": "Receita",
            "Transferência": "Transferência",
            "Desconhecido": "Desconhecido"
        }
        self.new_cat_type.set(type_map_reverse.get(values[2], "Desconhecido"))

    def delete_category(self):
        """Remove categoria selecionada"""
        selection = self.tree_categories.selection()
        if not selection:
            messagebox.showwarning("Atenção", "Selecione uma categoria para remover.")
            return

        item = self.tree_categories.item(selection[0])
        cat_id, cat_name = item['values'][0], item['values'][1]

        if messagebox.askyesno("Confirmar",
                               f"Tem certeza que deseja remover a categoria '{cat_name}'?\n\nEsta ação não pode ser desfeita."):
            conn = get_conn()
            try:
                # Verifica se a categoria está sendo usada
                usage = conn.execute(
                    "SELECT COUNT(*) as count FROM transactions WHERE category_id = ? AND Usuario = ?",
                    (cat_id, self.username)
                ).fetchone()

                if usage['count'] > 0:
                    messagebox.showerror("Erro",
                                         "Esta categoria está sendo usada em transações e não pode ser removida.")
                    return

                conn.execute("DELETE FROM categories WHERE id = ? AND Usuario = ?",
                             (cat_id, self.username))
                conn.commit()
                self.load_categories()
                messagebox.showinfo("Sucesso", "Categoria removida com sucesso!")

            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao remover categoria: {e}")
            finally:
                conn.close()

    def delete_expense_type(self, type_id):
        if messagebox.askyesno("Confirmar", "Excluir este tipo de despesa?"):
            conn = get_conn()
            conn.execute("DELETE FROM expense_types WHERE id=? AND Usuario=?", (type_id, self.username))
            conn.commit()
            conn.close()
            self.load_categories()

    def delete_income_type(self, type_id):
        if messagebox.askyesno("Confirmar", "Excluir este tipo de receita?"):
            conn = get_conn()
            conn.execute("DELETE FROM income_types WHERE id=? AND Usuario=?", (type_id, self.username))
            conn.commit()
            conn.close()
            self.load_categories()

    def delete_category_by_id(self, cat_id):
        # Verifica se está em uso antes de excluir
        conn = get_conn()
        count = conn.execute("SELECT COUNT(*) as cnt FROM transactions WHERE category_id=?", (cat_id,)).fetchone()[
            'cnt']

        if count > 0:
            conn.close()
            messagebox.showwarning("Atenção", f"Esta categoria é usada em {count} transações e não pode ser excluída.")
            return

        if messagebox.askyesno("Confirmar", "Excluir esta categoria?"):
            conn.execute("DELETE FROM categories WHERE id=? AND Usuario=?", (cat_id, self.username))
            conn.commit()
            conn.close()
            self.load_categories()
        else:
            conn.close()

    def add_expense_type(self):
        """Adiciona um novo tipo de despesa/prioridade"""
        name = self.ent_exp_type.get().strip()

        # Converte prioridade para int com segurança
        try:
            pr = int(self.cmb_priority.get())
        except:
            pr = 3

        if not name:
            return

        conn = get_conn()
        try:
            conn.execute("INSERT INTO expense_types(name, priority, Usuario) VALUES (?,?,?)", (name, pr, self.username))
            conn.commit()
            self.ent_exp_type.delete(0, "end")
            self.load_categories()  # Recarrega a tela
        except sqlite3.IntegrityError:
            messagebox.showwarning("Erro", "Este tipo de despesa já existe.")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao adicionar: {e}")
        finally:
            conn.close()

    def add_income_type(self):
        """Adiciona um novo tipo de receita"""
        name = self.ent_inc_type.get().strip()
        if not name:
            return

        conn = get_conn()
        try:
            conn.execute("INSERT INTO income_types(name, Usuario) VALUES (?,?)", (name, self.username))
            conn.commit()
            self.ent_inc_type.delete(0, "end")
            self.load_categories()  # Recarrega a tela
        except sqlite3.IntegrityError:
            messagebox.showwarning("Erro", "Este tipo de receita já existe.")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao adicionar: {e}")
        finally:
            conn.close()

    def load_types(self):
        conn = get_conn()
        exp = conn.execute("SELECT name, priority FROM expense_types WHERE Usuario = ? ORDER BY priority, name",
                           (self.username,)).fetchall()
        for i in self.tree_exp.get_children(): self.tree_exp.delete(i)
        for name, pr in exp: self.tree_exp.insert("", "end", values=(name, pr))
        inc = conn.execute("SELECT name FROM income_types WHERE Usuario = ? ORDER BY name", (self.username,)).fetchall()
        for i in self.tree_inc.get_children(): self.tree_inc.delete(i)
        for (name,) in inc: self.tree_inc.insert("", "end", values=(name,))
        conn.close()

    # === LÓGICA DE TIPOS DE DESPESA ===
    def prepare_edit_exp(self, item):
        """Prepara o formulário para editar tipo de despesa"""
        self.editing_exp_type_id = item['id']
        self.ent_exp_type.delete(0, 'end')
        self.ent_exp_type.insert(0, item['name'])
        self.cmb_priority.set(str(item['priority']))
        self.btn_save_exp.configure(text="Atualizar", fg_color=COLOR_WARN)  # Muda cor e texto

    def clear_exp_form(self):
        self.editing_exp_type_id = None
        self.ent_exp_type.delete(0, 'end')
        self.cmb_priority.set("3")
        self.btn_save_exp.configure(text="Adicionar", fg_color=["#3a7ebf", "#1f538d"])  # Cor padrão azul

    def save_expense_type(self):
        """Salva ou Atualiza Tipo de Despesa"""
        name = self.ent_exp_type.get().strip()
        prio = to_int_safe(self.cmb_priority.get())
        if not name: return

        conn = get_conn()
        try:
            if self.editing_exp_type_id:
                # UPDATE
                conn.execute("UPDATE expense_types SET name=?, priority=? WHERE id=? AND Usuario=?",
                             (name, prio, self.editing_exp_type_id, self.username))
            else:
                # INSERT
                conn.execute("INSERT INTO expense_types(name, priority, Usuario) VALUES (?,?,?)",
                             (name, prio, self.username))
            conn.commit()
            self.clear_exp_form()
            self.load_categories()
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao salvar: {e}")
        finally:
            conn.close()

    # === LÓGICA DE TIPOS DE RECEITA ===
    def prepare_edit_inc(self, item):
        self.editing_inc_type_id = item['id']
        self.ent_inc_type.delete(0, 'end')
        self.ent_inc_type.insert(0, item['name'])
        self.btn_save_inc.configure(text="Atualizar", fg_color=COLOR_WARN)

    def clear_inc_form(self):
        self.editing_inc_type_id = None
        self.ent_inc_type.delete(0, 'end')
        self.btn_save_inc.configure(text="Adicionar", fg_color=["#3a7ebf", "#1f538d"])

    def save_income_type(self):
        name = self.ent_inc_type.get().strip()
        if not name: return

        conn = get_conn()
        try:
            if self.editing_inc_type_id:
                conn.execute("UPDATE income_types SET name=? WHERE id=? AND Usuario=?",
                             (name, self.editing_inc_type_id, self.username))
            else:
                conn.execute("INSERT INTO income_types(name, Usuario) VALUES (?,?)",
                             (name, self.username))
            conn.commit()
            self.clear_inc_form()
            self.load_categories()
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao salvar: {e}")
        finally:
            conn.close()

    # === LÓGICA DE CATEGORIAS ===
    def prepare_edit_cat(self, item):
        self.editing_cat_id = item['id']
        self.ent_cat_name.delete(0, 'end')
        self.ent_cat_name.insert(0, item['name'])

        kind_map = {'expense': 'Despesa', 'income': 'Receita', 'transfer': 'Transferência', 'unknown': 'Outros'}
        self.cmb_cat_kind.set(kind_map.get(item['kind'], 'Outros'))

        if item['parent_name']:
            self.cmb_parent_cat.set(item['parent_name'])
        else:
            self.cmb_parent_cat.set("Nenhuma")

        self.btn_save_cat.configure(text="Atualizar", fg_color=COLOR_WARN)

    def clear_cat_form(self):
        self.editing_cat_id = None
        self.ent_cat_name.delete(0, 'end')
        self.cmb_cat_kind.set("Despesa")
        self.cmb_parent_cat.set("Nenhuma")
        self.btn_save_cat.configure(text="Adicionar", fg_color=["#3a7ebf", "#1f538d"])

    def save_category(self):
        name = self.ent_cat_name.get().strip()
        if not name: return

        type_map = {"Despesa": "expense", "Receita": "income", "Transferência": "transfer", "Outros": "unknown"}
        kind = type_map.get(self.cmb_cat_kind.get(), "unknown")
        parent_name = self.cmb_parent_cat.get()

        conn = get_conn()
        try:
            parent_id = None
            if parent_name != "Nenhuma":
                res = conn.execute("SELECT id FROM categories WHERE name=? AND Usuario=?",
                                   (parent_name, self.username)).fetchone()
                if res: parent_id = res['id']

            if self.editing_cat_id:
                # UPDATE
                conn.execute("UPDATE categories SET name=?, parent_id=?, kind=? WHERE id=? AND Usuario=?",
                             (name, parent_id, kind, self.editing_cat_id, self.username))
            else:
                # INSERT
                conn.execute("INSERT INTO categories(name, parent_id, kind, Usuario) VALUES (?,?,?,?)",
                             (name, parent_id, kind, self.username))

            conn.commit()
            self.clear_cat_form()
            self.load_categories()
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao salvar: {e}")
        finally:
            conn.close()


    # ===== Lista de Desejos =====
    def build_wishlist(self):
        """Constrói a aba Lista de Desejos com visual moderno (Cards)"""
        tab = self.tabs["Lista de Desejos"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        # Header
        top_frame = ctk.CTkFrame(tab, fg_color="transparent")
        top_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")

        title = ctk.CTkLabel(top_frame, text="Lista de Desejos",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.pack(side="left", anchor="w")

        ctk.CTkButton(top_frame, text="+ Novo Item", command=self.open_wish_editor, width=120).pack(side="right")

        # Container Scrollável
        self.wish_scroll_frame = ctk.CTkScrollableFrame(tab, fg_color="#2b2b2b")
        self.wish_scroll_frame.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

        self.load_wishlist()

    def load_wishlist(self):
        """Carrega a Lista de Desejos (Corrigido: 1=Alta Prioridade no topo)"""
        for w in self.wish_scroll_frame.winfo_children(): w.destroy()

        conn = get_conn()
        # MUDANÇA NO SQL: priority ASC para que 1 (Alta) apareça primeiro
        items = conn.execute("""
            SELECT id, title, priority, target_amount, due_date, status 
            FROM wishlist WHERE Usuario = ? 
            ORDER BY 
                CASE status 
                    WHEN 'em_andamento' THEN 1 
                    WHEN 'planejado' THEN 2 
                    WHEN 'concluido' THEN 3 
                    ELSE 4 
                END,
                priority ASC, 
                due_date ASC
        """, (self.username,)).fetchall()
        conn.close()

        if not items:
            ctk.CTkLabel(self.wish_scroll_frame, text="Sua lista está vazia.", font=ctk.CTkFont(size=14)).pack(pady=40)
            return

        status_colors = {'planejado': '#3498DB', 'em_andamento': '#F39C12', 'concluido': '#2ECC71',
                         'cancelado': '#E74C3C'}
        status_names = {'planejado': 'Planejado', 'em_andamento': 'Em Andamento', 'concluido': 'Concluído',
                        'cancelado': 'Cancelado'}

        for item in items:
            card = ctk.CTkFrame(self.wish_scroll_frame, corner_radius=10)
            card.pack(fill="x", padx=10, pady=6)

            # Info Frame
            info_frame = ctk.CTkFrame(card, fg_color="transparent")
            info_frame.pack(side="left", fill="both", expand=True, padx=15, pady=10)

            # Header do Card
            header = ctk.CTkFrame(info_frame, fg_color="transparent")
            header.pack(fill="x")

            st_name = status_names.get(item['status'], item['status'])
            st_color = status_colors.get(item['status'], 'gray')

            ctk.CTkLabel(header, text=item['title'], font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")
            ctk.CTkLabel(header, text=st_name, font=ctk.CTkFont(size=11, weight="bold"),
                         text_color="white", fg_color=st_color, corner_radius=6).pack(side="right", padx=5)

            # Dados
            dt_str = "Sem prazo"
            if item['due_date']:
                try:
                    dt_str = datetime.strptime(item['due_date'], '%Y-%m-%d').strftime('%d/%m/%Y')
                except:
                    dt_str = item['due_date']

            # Exibe prioridade visualmente
            prio = item['priority']
            prio_text = f"Alta ({prio})" if prio == 1 else f"Baixa ({prio})" if prio >= 4 else f"Média ({prio})"

            details = f"Meta: {format_brl(item['target_amount'])}  |  Prioridade: {prio_text}  |  Prazo: {dt_str}"
            ctk.CTkLabel(info_frame, text=details, font=ctk.CTkFont(size=12), text_color="gray").pack(anchor="w",
                                                                                                      pady=(5, 0))

            # Botões
            btn_frame = ctk.CTkFrame(card, fg_color="transparent")
            btn_frame.pack(side="right", padx=15)

            ctk.CTkButton(btn_frame, text="✏️", width=40, fg_color="transparent", border_width=1,
                          command=lambda i=item: self.open_wish_editor(i['id'])).pack(side="left", padx=2)
            ctk.CTkButton(btn_frame, text="🗑️", width=40, fg_color="transparent", border_width=1,
                          hover_color=COLOR_EXPENSE,
                          command=lambda i=item['id']: self.delete_wish(i)).pack(side="left", padx=2)

    def open_wish_editor(self, wish_id=None):
        """Abre editor de desejos (Sem Scrollbar e Blindada)"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus();
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.geometry("400x550")
        self.editor_window.title("Editar Desejo" if wish_id else "Novo Desejo")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)

        self.editor_wish_id = wish_id

        # Carregar dados do banco
        data = None
        if wish_id:
            conn = get_conn()
            row = conn.execute("SELECT * FROM wishlist WHERE id=?", (wish_id,)).fetchone()
            conn.close()
            if row:
                data = dict(row)

        # --- UI (USANDO FRAME NORMAL, SEM SCROLL) ---
        form = ctk.CTkFrame(self.editor_window, fg_color="transparent")
        form.pack(padx=20, pady=20, fill="both", expand=True)

        ctk.CTkLabel(form, text="O que você deseja?", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self.ed_wish_title = ctk.CTkEntry(form, placeholder_text="Ex: Carro Novo")
        self.ed_wish_title.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Valor da Meta (R$)", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self.ed_wish_target = ctk.CTkEntry(form)
        self.ed_wish_target.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Prioridade (1=Alta, 5=Baixa)", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self.cmb_wish_prio = ctk.CTkOptionMenu(form, values=["1", "2", "3", "4", "5"])
        self.cmb_wish_prio.set("1")
        self.cmb_wish_prio.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Prazo (DD/MM/AAAA)", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self.ed_wish_date = ctk.CTkEntry(form)
        self.ed_wish_date.bind("<KeyRelease>", lambda e: self.format_date_entry(self.ed_wish_date))
        self.ed_wish_date.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="Status", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self.cmb_wish_status = ctk.CTkOptionMenu(form, values=["Planejado", "Em Andamento", "Concluído", "Cancelado"])
        self.cmb_wish_status.pack(fill="x", pady=(0, 20))

        # --- PREENCHIMENTO DE DADOS ---
        if data:
            try:
                self.ed_wish_title.delete(0, 'end')
                self.ed_wish_title.insert(0, data.get('title', ''))

                self.ed_wish_target.delete(0, 'end')
                val = data.get('target_amount', 0)
                self.ed_wish_target.insert(0, str(val).replace('.', ','))

                prio = data.get('priority', 1)
                self.cmb_wish_prio.set(str(prio))

                if data.get('due_date'):
                    self.ed_wish_date.delete(0, 'end')
                    try:
                        dt_fmt = datetime.strptime(data['due_date'], '%Y-%m-%d').strftime('%d/%m/%Y')
                        self.ed_wish_date.insert(0, dt_fmt)
                    except:
                        self.ed_wish_date.insert(0, str(data['due_date']))

                st_map = {'planejado': 'Planejado', 'em_andamento': 'Em Andamento', 'concluido': 'Concluído',
                          'cancelado': 'Cancelado'}
                status_db = data.get('status', 'planejado')
                self.cmb_wish_status.set(st_map.get(status_db, 'Planejado'))
            except Exception as e:
                print(f"Erro não crítico ao preencher: {e}")

        # Botão chama a função save_wish que deve existir na classe
        ctk.CTkButton(form, text="Salvar", command=self.save_wish,
                      fg_color=COLOR_INCOME, height=40).pack(fill="x", pady=10)

    def save_wish(self):
        """Salva o desejo no banco de dados"""
        try:
            title = self.ed_wish_title.get().strip()
            amt = norm_decimal_br_to_float(self.ed_wish_target.get())
            prio = int(self.cmb_wish_prio.get())
            dt = parse_date_any(self.ed_wish_date.get())

            if not title:
                messagebox.showwarning("Atenção", "O título é obrigatório.", parent=self.editor_window)
                return

            st_map_rev = {'Planejado': 'planejado', 'Em Andamento': 'em_andamento', 'Concluído': 'concluido',
                          'Cancelado': 'cancelado'}
            status = st_map_rev.get(self.cmb_wish_status.get(), 'planejado')

            conn = get_conn()
            if self.editor_wish_id:
                conn.execute(
                    "UPDATE wishlist SET title=?, target_amount=?, priority=?, due_date=?, status=? WHERE id=?",
                    (title, amt, prio, dt, status, self.editor_wish_id))
            else:
                conn.execute(
                    "INSERT INTO wishlist (title, target_amount, priority, due_date, status, Usuario) VALUES (?,?,?,?,?,?)",
                    (title, amt, prio, dt, status, self.username))
            conn.commit()
            conn.close()

            self.editor_window.destroy()
            self.load_wishlist()

        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao salvar: {e}", parent=self.editor_window)

    def delete_wish(self, wish_id):
        if messagebox.askyesno("Confirmar", "Remover este desejo?"):
            conn = get_conn()
            conn.execute("DELETE FROM wishlist WHERE id=?", (wish_id,))
            conn.commit()
            conn.close()
            self.load_wishlist()

    # ===== Orçamentos =====
    def build_budgets(self):
        tab = self.tabs["Orçamentos"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(1, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=2)

        title = ctk.CTkLabel(tab, text="Orçamentos Mensais",
                             font=ctk.CTkFont(family=DEFAULT_FONT_FAMILY, size=24, weight="bold"))
        title.grid(row=0, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="w")

        # --- Frame da Esquerda (Formulário) ---
        form_frame = ctk.CTkFrame(tab)
        form_frame.grid(row=1, column=0, padx=(10, 5), pady=10, sticky="nsew")

        conn = get_conn()
        self.expense_categories_map = get_all_categories_kv(conn, kind='expense', usuario=self.username)
        conn.close()
        expense_categories = list(self.expense_categories_map.keys())

        ctk.CTkLabel(form_frame, text="Competência (MM/AAAA):", font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x",
                                                                                                               padx=15,
                                                                                                               pady=(15,
                                                                                                                     5))

        # Navegação de Mês com formato MM/AAAA
        month_nav_frame = ctk.CTkFrame(form_frame, fg_color="transparent")
        month_nav_frame.pack(fill="x", padx=15, pady=5)

        self.btn_prev_month = ctk.CTkButton(month_nav_frame, text="<", width=40, command=self.prev_month_budget)
        self.btn_prev_month.pack(side="left")

        self.ed_bud_month = ctk.CTkEntry(month_nav_frame, placeholder_text="Ex: 11/2025")
        # Formato inicial MM/AAAA
        self.ed_bud_month.insert(0, date.today().strftime('%m/%Y'))
        self.ed_bud_month.pack(side="left", fill="x", expand=True, padx=5)
        self.ed_bud_month.bind("<Return>", lambda e: self.load_budgets())
        self.ed_bud_month.bind("<KeyRelease>", self.format_month_year_budget)

        self.btn_next_month = ctk.CTkButton(month_nav_frame, text=">", width=40, command=self.next_month_budget)
        self.btn_next_month.pack(side="left")

        ctk.CTkLabel(form_frame, text="Categoria:", font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x", padx=15,
                                                                                                   pady=(10, 5))
        self.cmb_bud_category = ctk.CTkOptionMenu(form_frame, values=expense_categories or ["Nenhuma Categoria"])
        self.cmb_bud_category.pack(fill="x", padx=15, pady=5)

        ctk.CTkLabel(form_frame, text="Valor Orçado (R$):", font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x",
                                                                                                           padx=15,
                                                                                                           pady=(10, 5))
        self.ed_bud_amount = ctk.CTkEntry(form_frame, placeholder_text="Ex: 800,00")
        self.ed_bud_amount.pack(fill="x", padx=15, pady=5)

        self.btn_bud_save = ctk.CTkButton(form_frame, text="Salvar Orçamento", command=self.save_budget)
        self.btn_bud_save.pack(fill="x", padx=15, pady=(20, 5))

        self.btn_bud_clear = ctk.CTkButton(form_frame, text="Novo (Limpar)", command=self.clear_budget_form,
                                           fg_color="transparent", border_width=1)
        self.btn_bud_clear.pack(fill="x", padx=15, pady=5)

        self.btn_bud_delete = ctk.CTkButton(form_frame, text="Remover Selecionado", command=self.delete_budget,
                                            fg_color=COLOR_EXPENSE, hover_color="#C0392B")
        self.btn_bud_delete.pack(fill="x", padx=15, pady=(5, 15))
        self.budget_selected_id = None

        # --- Frame da Direita (Lista) ---
        self.bud_scroll_frame = ctk.CTkScrollableFrame(tab)
        self.bud_scroll_frame.grid(row=1, column=1, padx=(5, 10), pady=10, sticky="nsew")

        self.load_budgets()  # Carga inicial

    def format_month_year_budget(self, event):
        """Aplica máscara MM/AAAA no campo de competência do orçamento"""
        text = self.ed_bud_month.get().replace("/", "")
        if len(text) > 6:
            text = text[:6]
        if len(text) > 2:
            text = f"{text[:2]}/{text[2:]}"
        self.ed_bud_month.delete(0, "end")
        self.ed_bud_month.insert(0, text)

    def change_budget_month(self, months_to_add):
        """Navega entre os meses do orçamento com formato MM/AAAA"""
        try:
            current_month_str = self.ed_bud_month.get()
            month, year = current_month_str.split('/')
            current_date = date(int(year), int(month), 1)
            new_date = add_months(current_date, months_to_add)
            self.ed_bud_month.delete(0, 'end')
            self.ed_bud_month.insert(0, new_date.strftime('%m/%Y'))  # MM/AAAA
            self.load_budgets()
        except Exception as e:
            print(f"Erro ao mudar mês: {e}")
            self.ed_bud_month.delete(0, 'end')
            self.ed_bud_month.insert(0, date.today().strftime('%m/%Y'))

    def prev_month_budget(self):
        self.change_budget_month(-1)

    def next_month_budget(self):
        self.change_budget_month(1)

    def load_budgets(self):
        for w in self.bud_scroll_frame.winfo_children():
            w.destroy()

        conn = get_conn()

        # Converter MM/AAAA para AAAA-MM
        month_filter_str = self.ed_bud_month.get()
        try:
            month, year = month_filter_str.split('/')
            month_filter = f"{year}-{month.zfill(2)}"
        except:
            # Fallback para formato atual
            month_filter = date.today().strftime('%Y-%m')
            month_display = date.today().strftime('%m/%Y')
            self.ed_bud_month.delete(0, 'end')
            self.ed_bud_month.insert(0, month_display)

        rows = get_budgets_summary(conn, month_filter, self.username)
        conn.close()

        if not rows:
            ctk.CTkLabel(self.bud_scroll_frame, text="Nenhum orçamento definido para este mês.").pack(padx=10, pady=20)
            return

        for r in rows:
            self.create_budget_card(self.bud_scroll_frame, r)

    def create_budget_card(self, master, budget_data):
        card = ctk.CTkFrame(master, corner_radius=12)
        card.pack(fill="x", padx=10, pady=5)

        orcado = budget_data['orcado']
        gasto = budget_data['gasto']
        saldo = orcado - gasto

        row1 = ctk.CTkFrame(card, fg_color="transparent");
        row1.pack(fill="x", padx=10, pady=(5, 0))

        # Formatar competência como MM/AAAA
        competencia = format_month_year(budget_data['month_year'])
        ctk.CTkLabel(row1, text=budget_data['category_name'], font=ctk.CTkFont(size=16, weight="bold")).pack(
            side="left", anchor="w")
        ctk.CTkLabel(row1, text=competencia, font=ctk.CTkFont(size=12), text_color="gray").pack(
            side="left", padx=(10, 0), anchor="w")

        def on_select():
            self.cmb_bud_category.set(budget_data['category_name'])
            # Manter formato MM/AAAA
            competencia_display = format_month_year(budget_data['month_year'])
            self.ed_bud_month.delete(0, "end")
            self.ed_bud_month.insert(0, competencia_display)
            self.ed_bud_amount.delete(0, "end")
            self.ed_bud_amount.insert(0, str(orcado).replace(".", ","))
            self.budget_selected_id = budget_data['id']
            self.btn_bud_save.configure(text="Atualizar Orçamento")

        ctk.CTkButton(row1, text="Editar", width=60, command=on_select, fg_color="transparent", border_width=1).pack(
            side="right", anchor="e")

        progress = 0.0
        if orcado > 0:
            progress = gasto / orcado

        progress_color = COLOR_INCOME
        if progress > 0.7: progress_color = COLOR_WARN
        if progress > 0.9: progress_color = COLOR_EXPENSE

        bar = ctk.CTkProgressBar(card, progress_color=progress_color, fg_color="#333333")
        bar.set(progress if 0 < progress < 1 else (1 if progress >= 1 else 0))
        bar.pack(fill="x", padx=10, pady=8)

        row3 = ctk.CTkFrame(card, fg_color="transparent");
        row3.pack(fill="x", padx=10, pady=(0, 10))
        row3.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(row3, text="Gasto", font=ctk.CTkFont(size=11), text_color="gray").grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(row3, text="Orçado", font=ctk.CTkFont(size=11), text_color="gray").grid(row=0, column=1,
                                                                                             sticky="w")
        ctk.CTkLabel(row3, text="Saldo", font=ctk.CTkFont(size=11), text_color="gray").grid(row=0, column=2, sticky="e")

        ctk.CTkLabel(row3, text=format_brl(gasto), font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=progress_color).grid(row=1, column=0, sticky="w")
        ctk.CTkLabel(row3, text=format_brl(orcado), font=ctk.CTkFont(size=13)).grid(row=1, column=1, sticky="w")
        ctk.CTkLabel(row3, text=format_brl(saldo), font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=COLOR_INCOME if saldo > 0 else COLOR_EXPENSE).grid(row=1, column=2, sticky="e")

    def save_budget(self):
        cat_name = self.cmb_bud_category.get()
        month_display = self.ed_bud_month.get().strip()  # MM/AAAA
        amount = norm_decimal_br_to_float(self.ed_bud_amount.get())

        if not cat_name or cat_name == "Nenhuma Categoria" or not month_display or amount <= 0:
            messagebox.showwarning("Atenção", "Preencha Categoria, Competência (MM/AAAA) e Valor (positivo).");
            return

        # Converter MM/AAAA para AAAA-MM
        try:
            month, year = month_display.split('/')
            month_filter = f"{year}-{month.zfill(2)}"
        except:
            messagebox.showerror("Erro", "Formato de competência inválido. Use MM/AAAA (ex: 11/2025)")
            return

        conn = get_conn()
        cat_id = self.expense_categories_map.get(cat_name)
        if not cat_id:
            messagebox.showerror("Erro", "Categoria de despesa não encontrada.");
            conn.close();
            return

        try:
            if self.budget_selected_id:
                conn.execute("UPDATE budgets SET category_id=?, month_year=?, amount=? WHERE id=?",
                             (cat_id, month_filter, amount, self.budget_selected_id))
            else:
                try:
                    conn.execute("INSERT INTO budgets (category_id, month_year, amount, Usuario) VALUES (?, ?, ?, ?)",
                                 (cat_id, month_filter, amount, self.username))
                except sqlite3.IntegrityError:
                    conn.execute("UPDATE budgets SET amount=? WHERE category_id=? AND month_year=? AND Usuario=?",
                                 (amount, cat_id, month_filter, self.username))
            conn.commit()
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao salvar: {e}")
        finally:
            conn.close()
        self.load_budgets();
        self.clear_budget_form()

    def clear_budget_form(self):
        self.budget_selected_id = None
        self.ed_bud_amount.delete(0, "end")
        self.btn_bud_save.configure(text="Salvar Orçamento")
        if self.expense_categories_map:
            self.cmb_bud_category.set(list(self.expense_categories_map.keys())[0])

    def on_budget_select(self, evt):
        pass

    def delete_budget(self):
        if not self.budget_selected_id:
            messagebox.showwarning("Atenção", "Selecione um orçamento na lista (clicando em 'Editar') para remover.");
            return
        if messagebox.askyesno("Confirmar", "Tem certeza que deseja remover este orçamento?"):
            conn = get_conn();
            conn.execute("DELETE FROM budgets WHERE id=?", (self.budget_selected_id,));
            conn.commit();
            conn.close()
            self.load_budgets();
            self.clear_budget_form()

    # ===== Janela de Perfil do Usuário =====
    def build_user_profile_window(self):
        """Janela para cadastrar dados do usuário"""
        if self.editor_window is not None and self.editor_window.winfo_exists():
            self.editor_window.focus()
            return

        self.editor_window = ctk.CTkToplevel(self)
        self.editor_window.title("Perfil do Usuário")
        self.editor_window.geometry("500x600")
        self.editor_window.attributes("-topmost", True)
        self.editor_window.transient(self)

        # Verificar se já existe perfil
        conn = get_conn()
        user_data = conn.execute("SELECT * FROM user_profile LIMIT 1").fetchone()
        conn.close()

        # Frame principal com scroll
        main_frame = ctk.CTkScrollableFrame(self.editor_window)
        main_frame.pack(padx=20, pady=20, fill="both", expand=True)

        ctk.CTkLabel(main_frame, text="Dados Pessoais",
                     font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(0, 20))

        # Campos do formulário
        fields = [
            ("Nome Completo", "nome"),
            ("E-mail", "email"),
            ("Telefone", "telefone"),
            ("CPF", "cpf"),
            ("Data de Nascimento", "data_nascimento"),
            ("Endereço", "endereco"),
            ("Cidade", "cidade"),
            ("Estado", "estado"),
            ("CEP", "cep")
        ]

        entries = {}
        for i, (label, field) in enumerate(fields):
            ctk.CTkLabel(main_frame, text=label, font=ctk.CTkFont(size=12)).pack(anchor="w", pady=(10, 5))
            entry = ctk.CTkEntry(main_frame, placeholder_text=f"Digite seu {label.lower()}")

            # Aplicar máscaras
            if field == "telefone":
                entry.bind("<KeyRelease>", lambda e, entry=entry: self.format_phone(entry))
            elif field == "cpf":
                entry.bind("<KeyRelease>", lambda e, entry=entry: self.format_cpf(entry))
            elif field == "cep":
                entry.bind("<KeyRelease>", lambda e, entry=entry: self.format_cep(entry))
            elif field == "data_nascimento":
                entry.bind("<KeyRelease>", lambda e, entry=entry: self.format_date(entry))

            if user_data and user_data[field]:
                entry.insert(0, user_data[field])
            entry.pack(fill="x", pady=(0, 10))
            entries[field] = entry

        def save_profile():
            try:
                conn = get_conn()
                values = {field: entry.get().strip() for field, entry in entries.items()}

                if user_data:
                    # Update
                    set_clause = ", ".join([f"{field} = ?" for field in entries.keys()])
                    params = list(values.values()) + [user_data['id']]
                    conn.execute(f"UPDATE user_profile SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
                                 params)
                else:
                    # Insert
                    columns = ", ".join(entries.keys())
                    placeholders = ", ".join(["?"] * len(entries))
                    params = list(values.values())
                    conn.execute(f"INSERT INTO user_profile ({columns}) VALUES ({placeholders})", params)

                conn.commit()
                conn.close()
                messagebox.showinfo("Sucesso", "Perfil salvo com sucesso!", parent=self.editor_window)
                self.editor_window.destroy()

            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao salvar perfil: {e}", parent=self.editor_window)

        ctk.CTkButton(main_frame, text="Salvar Perfil", command=save_profile).pack(pady=20)

    def format_phone(self, entry):
        text = entry.get().replace("(", "").replace(")", "").replace("-", "").replace(" ", "")
        if len(text) > 11:
            text = text[:11]
        if len(text) > 0:
            if len(text) <= 2:
                text = f"({text}"
            elif len(text) <= 7:
                text = f"({text[:2]}) {text[2:]}"
            else:
                text = f"({text[:2]}) {text[2:7]}-{text[7:]}"
        entry.delete(0, "end")
        entry.insert(0, text)

    def format_cpf(self, entry):
        text = entry.get().replace(".", "").replace("-", "")
        if len(text) > 11:
            text = text[:11]
        if len(text) > 0:
            if len(text) <= 3:
                text = f"{text}"
            elif len(text) <= 6:
                text = f"{text[:3]}.{text[3:]}"
            elif len(text) <= 9:
                text = f"{text[:3]}.{text[3:6]}.{text[6:]}"
            else:
                text = f"{text[:3]}.{text[3:6]}.{text[6:9]}-{text[9:]}"
        entry.delete(0, "end")
        entry.insert(0, text)

    def format_cep(self, entry):
        text = entry.get().replace("-", "")
        if len(text) > 8:
            text = text[:8]
        if len(text) > 5:
            text = f"{text[:5]}-{text[5:]}"
        entry.delete(0, "end")
        entry.insert(0, text)

    def format_date(self, entry):
        text = entry.get().replace("/", "")
        if len(text) > 8:
            text = text[:8]
        if len(text) > 0:
            if len(text) <= 2:
                text = f"{text}"
            elif len(text) <= 4:
                text = f"{text[:2]}/{text[2:]}"
            else:
                text = f"{text[:2]}/{text[2:4]}/{text[4:]}"
        entry.delete(0, "end")
        entry.insert(0, text)

    # ===== Configurações =====
    def build_config(self):
        tab = self.tabs["Configurações"]
        for w in tab.winfo_children(): w.destroy()

        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(tab)
        scroll.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        scroll.grid_columnconfigure(1, weight=1)

        # Título
        title = ctk.CTkLabel(scroll, text="Configurações da API Gemini",
                             font=ctk.CTkFont(size=20, weight="bold"))
        title.grid(row=0, column=0, columnspan=2, pady=(0, 20), sticky="w")

        row = 1

        # === CHAVES FREE ===
        free_frame = ctk.CTkFrame(scroll)
        free_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 15))
        free_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(free_frame, text="🔑 CHAVES FREE TIER",
                     font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=10,
                                                                    pady=10)

        self.free_keys_entries = []
        self.free_project_entries = []

        for i in range(3):
            ctk.CTkLabel(free_frame, text=f"Chave {i + 1}:").grid(row=i + 2, column=0, padx=10, pady=5, sticky="w")
            key_entry = ctk.CTkEntry(free_frame, placeholder_text=f"Chave API Free {i + 1}", width=300)
            key_entry.grid(row=i + 2, column=1, padx=10, pady=5, sticky="ew")
            self.free_keys_entries.append(key_entry)

            ctk.CTkLabel(free_frame, text=f"Proj ID {i + 1}:").grid(row=i + 2, column=2, padx=10, pady=5, sticky="w")
            project_entry = ctk.CTkEntry(free_frame, placeholder_text=f"ID {i + 1}", width=150)
            project_entry.grid(row=i + 2, column=3, padx=10, pady=5, sticky="ew")
            self.free_project_entries.append(project_entry)

        row += 1

        # === CHAVES PREMIUM ===
        premium_frame = ctk.CTkFrame(scroll)
        premium_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 15))
        premium_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(premium_frame, text="💎 CHAVES PREMIUM TIER",
                     font=ctk.CTkFont(size=16, weight="bold"), text_color="#9B59B6").grid(row=0, column=0, columnspan=2,
                                                                                          sticky="w", padx=10, pady=10)

        self.premium_keys_entries = []
        self.premium_project_entries = []

        for i in range(3):
            ctk.CTkLabel(premium_frame, text=f"Chave Prem {i + 1}:").grid(row=i + 3, column=0, padx=10, pady=5,
                                                                          sticky="w")
            key_entry = ctk.CTkEntry(premium_frame, placeholder_text=f"Chave API Premium {i + 1}", width=300)
            key_entry.grid(row=i + 3, column=1, padx=10, pady=5, sticky="ew")
            self.premium_keys_entries.append(key_entry)

            ctk.CTkLabel(premium_frame, text=f"Proj ID {i + 1}:").grid(row=i + 3, column=2, padx=10, pady=5,
                                                                       sticky="w")
            project_entry = ctk.CTkEntry(premium_frame, placeholder_text=f"ID {i + 1}", width=150)
            project_entry.grid(row=i + 3, column=3, padx=10, pady=5, sticky="ew")
            self.premium_project_entries.append(project_entry)

        row += 1

        # === MODELOS (NOVO) ===
        models_frame = ctk.CTkFrame(scroll)
        models_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 15))
        models_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(models_frame, text="🤖 VERSÕES DOS MODELOS (Editável)",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=10,
                                                                    pady=10)

        ctk.CTkLabel(models_frame,
                     text="Atualize aqui quando o Google lançar novos modelos (ex: gemini-3.0-flash)").grid(row=1,
                                                                                                            column=0,
                                                                                                            columnspan=2,
                                                                                                            sticky="w",
                                                                                                            padx=10,
                                                                                                            pady=(0, 5))

        # Modelo Simples
        ctk.CTkLabel(models_frame, text="Modelo Rápido (Simple):").grid(row=2, column=0, padx=10, pady=5, sticky="w")
        self.ed_model_simple = ctk.CTkEntry(models_frame, placeholder_text="gemini-2.5-flash-lite")
        self.ed_model_simple.grid(row=2, column=1, padx=10, pady=5, sticky="ew")

        # Modelo Médio
        ctk.CTkLabel(models_frame, text="Modelo Padrão (Medium):").grid(row=3, column=0, padx=10, pady=5, sticky="w")
        self.ed_model_medium = ctk.CTkEntry(models_frame, placeholder_text="gemini-2.5-flash")
        self.ed_model_medium.grid(row=3, column=1, padx=10, pady=5, sticky="ew")

        # Modelo Complexo
        ctk.CTkLabel(models_frame, text="Modelo Potente (Complex):").grid(row=4, column=0, padx=10, pady=5, sticky="w")
        self.ed_model_complex = ctk.CTkEntry(models_frame,
                                             placeholder_text="gemini-2.5-flash")  # ou pro se tiver acesso
        self.ed_model_complex.grid(row=4, column=1, padx=10, pady=5, sticky="ew")

        row += 1

        # === CONFIGURAÇÕES GERAIS ===
        settings_frame = ctk.CTkFrame(scroll)
        settings_frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 20))

        ctk.CTkLabel(settings_frame, text="⚙️ PREFERÊNCIAS",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=10)

        self.auto_rotate_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(settings_frame, text="Rotacionar chaves automaticamente",
                        variable=self.auto_rotate_var).grid(row=1, column=0, sticky="w", padx=10, pady=5)

        self.search_warning_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(settings_frame, text="Avisar custo de busca web",
                        variable=self.search_warning_var).grid(row=2, column=0, sticky="w", padx=10, pady=5)

        # Botões
        btn_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_frame.grid(row=row + 1, column=0, columnspan=2, pady=20)

        ctk.CTkButton(btn_frame, text="Salvar Configurações", command=self.save_api_config,
                      fg_color=COLOR_INCOME).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Recarregar", command=self.load_api_config_display,
                      fg_color="transparent", border_width=1).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Testar Conexão", command=self.test_api_connection,
                      fg_color=COLOR_NEUTRAL).pack(side="left", padx=5)

        self.config_status_label = ctk.CTkLabel(scroll, text="", font=ctk.CTkFont(size=12))
        self.config_status_label.grid(row=row + 2, column=0, columnspan=2, pady=10)

        self.load_api_config_display()

    def load_api_config_display(self):
        """Carrega configurações API na interface, incluindo modelos"""
        try:
            config = self.gemini_ai.config

            # Free keys
            free_keys = config.get('free_tier', {}).get('gemini_api_keys', ['', '', ''])
            free_projects = config.get('free_tier', {}).get('project_ids', ['', '', ''])
            for i, entry in enumerate(self.free_keys_entries):
                entry.delete(0, "end")
                if i < len(free_keys): entry.insert(0, free_keys[i])
            for i, entry in enumerate(self.free_project_entries):
                entry.delete(0, "end")
                if i < len(free_projects): entry.insert(0, free_projects[i])

            # Premium keys
            premium_keys = config.get('premium_tier', {}).get('gemini_api_keys', ['', '', ''])
            premium_projects = config.get('premium_tier', {}).get('project_ids', ['', '', ''])
            for i, entry in enumerate(self.premium_keys_entries):
                entry.delete(0, "end")
                if i < len(premium_keys): entry.insert(0, premium_keys[i])
            for i, entry in enumerate(self.premium_project_entries):
                entry.delete(0, "end")
                if i < len(premium_projects): entry.insert(0, premium_projects[i])

            # Settings & Modelos
            settings = config.get('settings', {})
            models = settings.get('models', {})

            self.auto_rotate_var.set(settings.get('auto_rotate_keys', True))
            self.search_warning_var.set(settings.get('search_cost_warning', True))

            # Carregar Modelos
            self.ed_model_simple.delete(0, "end")
            self.ed_model_simple.insert(0, models.get('simple', 'gemini-2.5-flash-lite'))

            self.ed_model_medium.delete(0, "end")
            self.ed_model_medium.insert(0, models.get('medium', 'gemini-2.5-flash'))

            self.ed_model_complex.delete(0, "end")
            self.ed_model_complex.insert(0, models.get('complex', 'gemini-2.5-flash'))

            self.config_status_label.configure(text="Configurações carregadas", text_color=COLOR_INCOME)

        except Exception as e:
            self.config_status_label.configure(text=f"Erro ao carregar: {e}", text_color=COLOR_EXPENSE)

    def save_api_config(self):
        """Salva configurações API incluindo os nomes dos modelos"""
        try:
            # Coleta dados das chaves (seguro)
            free_keys = [e.get().strip() for e in self.free_keys_entries] if hasattr(self, 'free_keys_entries') else []
            free_projs = [e.get().strip() for e in self.free_project_entries] if hasattr(self, 'free_project_entries') else []
            prem_keys = [e.get().strip() for e in self.premium_keys_entries] if hasattr(self, 'premium_keys_entries') else []
            prem_projs = [e.get().strip() for e in self.premium_project_entries] if hasattr(self, 'premium_project_entries') else []

            # Coleta Modelos
            model_simple = self.ed_model_simple.get().strip() or 'gemini-2.5-flash-lite'
            model_medium = self.ed_model_medium.get().strip() or 'gemini-2.5-flash'
            model_complex = self.ed_model_complex.get().strip() or 'gemini-2.5-flash'

            config_data = {
                "free_tier": {
                    "gemini_api_keys": free_keys,
                    "project_ids": free_projs
                },
                "premium_tier": {
                    "gemini_api_keys": prem_keys,
                    "project_ids": prem_projs
                },
                "settings": {
                    "auto_rotate_keys": self.auto_rotate_var.get(),
                    "search_cost_warning": self.search_warning_var.get(),
                    "max_search_queries_per_day": 10,
                    "models": {
                        "simple": model_simple,
                        "medium": model_medium,
                        "complex": model_complex
                    }
                }
            }

            # Salvar
            config_path = os.path.join(app_dir(), "config_api.json")
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)

            # Atualizar instância
            self.gemini_ai.config = config_data
            # Atualiza os modelos na memória da classe GeminiAI imediatamente
            self.gemini_ai.models_by_complexity = {
                'simple': [model_simple],
                'medium': [model_medium],
                'complex': [model_complex]
            }

            self.config_status_label.configure(text="Configurações salvas!", text_color=COLOR_INCOME)
            messagebox.showinfo("Sucesso", "Configurações salvas!")

        except Exception as e:
            self.config_status_label.configure(text=f"Erro ao salvar: {e}", text_color=COLOR_EXPENSE)

    def test_api_connection(self):
        """Testa conexão usando o modelo configurado como 'Simple'"""
        try:
            # Pega a chave free
            api_key, project_id = self.gemini_ai.get_api_config(use_search=False)

            # Pega o nome do modelo configurado (Simple)
            # Acessa diretamente do dicionário da classe GeminiAI
            model_name = self.gemini_ai.models_by_complexity['simple'][0]

            import google.generativeai as genai
            genai.configure(api_key=api_key)

            self.config_status_label.configure(text=f"⏳ Testando com {model_name}...", text_color="orange")
            self.update()

            model = genai.GenerativeModel(model_name)
            response = model.generate_content("Teste de conexão - responda apenas 'OK'")

            if response.text:
                self.config_status_label.configure(text=f"✅ Conexão Free OK ({model_name})", text_color=COLOR_INCOME)
            else:
                self.config_status_label.configure(text="❌ Erro na conexão Free (Resposta vazia)",
                                                   text_color=COLOR_EXPENSE)

        except Exception as e:
            self.config_status_label.configure(text=f"❌ Erro: {str(e)[:100]}...", text_color=COLOR_EXPENSE)

    # ⬇️⬇️⬇️ ADICIONAR ESTAS 2 FUNÇÕES APÓS as 3 funções de API ⬇️⬇️⬇️

    def suggest_smart_budgets(self, month_year):
        """Sugere orçamentos baseados em histórico + situação atual"""
        conn = get_conn()

        # Situação financeira atual
        accounts = get_accounts_with_balance(conn, self.username)
        total_balance = sum(acc['Saldo'] for acc in accounts if acc['type'] != 'cartão_credito')
        cash_flow = get_cashflow_monthly(conn, self.username)

        # Histórico de gastos
        query = """
            SELECT c.name as category, 
                   AVG(-t.amount) as avg_spent,
                   COUNT(*) as count,
                   MAX(-t.amount) as max_spent,
                   c.kind
            FROM transactions t
            JOIN categories c ON t.category_id = c.id
            WHERE t.amount < 0 
            AND t.posted_date >= date('now', '-3 months')
            AND c.kind = 'expense'
            AND t.Usuario = ?
            GROUP BY c.name
            HAVING count >= 2
        """
        history = conn.execute(query, (self.username,)).fetchall()
        conn.close()

        if not history:
            return "📊 Não há histórico suficiente para análise"

        # Analisar situação
        prompt = f"""Analise esta situação financeira e sugira orçamentos realistas para {month_year}:

    SITUAÇÃO ATUAL:
    - Saldo total: R$ {total_balance:,.2f}
    - Últimos meses: {', '.join([f"{row['Competência']}: R$ {row['Líquido']:,.2f}" for row in cash_flow[:3]])}

    HISTÓRICO DE GASTOS (3 meses):
    {chr(10).join([f"- {row['category']}: R$ {row['avg_spent']:.2f} (média), R$ {row['max_spent']:.2f} (máx), {row['count']} transações" for row in history])}

    Considere:
    1. A situação atual do usuário (saldos e fluxo)
    2. Padrões de gastos históricos
    3. Categorias essenciais vs supérfluas
    4. Metas de economia realistas
    5. Possibilidade de ajustes baseado no contexto

    Sugira orçamentos específicos por categoria, justificando cada valor baseado na análise completa."""

        return self.gemini_ai.generate_content(prompt, use_search=False)

    def research_product(self, product_name):
        """Pesquisa produto com aviso sobre necessidade de premium"""
        if not self.gemini_ai.config.get('premium_tier', {}).get('gemini_api_keys', [''])[0]:
            return "🔍 **BUSCA WEB REQUER CHAVE PREMIUM**\n\n" \
                   "Para pesquisar preços e opções de produtos, configure uma chave premium " \
                   "na aba Configurações > API Gemini.\n\n" \
                   "Esta funcionalidade usa Google Search que requer billing ativado."

        prompt = f"""Pesquise informações atualizadas sobre: {product_name}

    Forneça:
    1. Faixa de preço atual no mercado brasileiro
    2. Melhores opções de compra (online/offline) 
    3. Marcas recomendadas e variações
    4. Períodos promocionais comuns
    5. Dicas para economizar

    Inclua preços aproximados em Reais e seja específico."""

        return self.gemini_ai.generate_content(prompt, use_search=True)

    def load_api_config(self):
        """Carrega as configurações da API (Redireciona para o display se disponível)"""
        # Se a interface de configuração já foi construída, atualiza os campos visuais
        if hasattr(self, 'free_keys_entries'):
            self.load_api_config_display()
        else:
            # Se a interface não existe, apenas recarrega na instância da IA
            try:
                self.gemini_ai.config = self.gemini_ai.load_config()
            except Exception as e:
                print(f"Erro ao recarregar config em background: {e}")

    def apply_dbdir(self):
        new_dir = self.ed_dir.get().strip()
        if not new_dir:
            messagebox.showwarning("Atenção", "Informe um diretório.");
            return
        try:
            os.makedirs(new_dir, exist_ok=True)
            new_path = os.path.join(new_dir, os.path.basename(DB_PATH))
            if os.path.abspath(DB_PATH) != os.path.abspath(new_path) and os.path.exists(DB_PATH):
                import shutil;
                shutil.move(DB_PATH, new_path)

            os.environ["PLANNER_DB_DIR"] = new_dir
            messagebox.showinfo("OK",
                                f"Diretório aplicado para '{new_dir}'.\n\nFeche e abra o aplicativo para usar o novo local.")
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao aplicar: {e}")

    def on_closing(self):
        """Executado ao fechar a aplicação - deleta a sessão"""
        try:
            session_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "planner_session.json")
            if os.path.exists(session_file):
                os.remove(session_file)
                print("Sessão removida com sucesso.")
        except Exception as e:
            print(f"Erro ao remover sessão: {e}")

        self.destroy()


def main():
    # Verificar se existe sessão de login
    try:
        import json
        session_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "planner_session.json")
        if os.path.exists(session_file):
            with open(session_file, 'r', encoding='utf-8') as f:
                session_data = json.load(f)
                username = session_data.get('username')
        else:
            # Se não existe sessão, executar login
            from login_planner import run_login
            success, username = run_login()
            if not success or not username:
                print("Login falhou ou foi cancelado.")
                return
    except Exception as e:
        print(f"Erro ao verificar sessão: {e}")
        username = "default"

    try:
        import locale
        locales_to_try = ['pt_BR.UTF-8', 'pt_BR.utf8', 'ptb', 'Portuguese_Brazil.1252', 'Portuguese']
        for loc in locales_to_try:
            try:
                locale.setlocale(locale.LC_TIME, loc)
                print(f"Locale de tempo definido para {loc}")
                break
            except locale.Error:
                continue
    except Exception as e:
        print(f"Aviso: Não foi possível definir o locale pt_BR. Datas podem aparecer em inglês. Erro: {e}")

    os.makedirs(DB_DIR, exist_ok=True)
    app = ProApp(username=username)
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()


if __name__ == "__main__":
    main()