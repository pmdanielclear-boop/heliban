import datetime
import requests
import flet as ft

# Gráficos (PieChart, BarChart, etc.) vivem no pacote separado "flet-charts"
# desde que foram removidos do núcleo do Flet. Instale com: pip install flet-charts
try:
    import flet_charts as fc
    PieChart = fc.PieChart
    PieChartSection = fc.PieChartSection
    print(f"[Heliban] flet_charts importado com sucesso: {fc.__file__}")
except ImportError as import_err:
    fc = None
    PieChart = None
    PieChartSection = None
    print(f"[Heliban] AVISO: não foi possível importar flet_charts ({import_err}). "
          f"O gráfico de pizza ficará indisponível até rodar: pip install flet-charts")

# ── Configuração do Firebase Realtime Database ──────────────────────────────
FIREBASE_URL = "https://heliban-default-rtdb.firebaseio.com"

CATEGORIES_CACHE = {
    "Receita": ["Salário", "Investimentos", "Freelance", "Outros"],
    "Gasto": ["Alimentação", "Transporte", "Moradia", "Lazer", "Saúde", "Educação", "Impostos", "Outros"]
}

MESES_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
]

def month_label(year_month: str) -> str:
    """Converte 'YYYY-MM' em 'Mês de AAAA' (ex.: '2026-07' -> 'Julho de 2026')."""
    year, month = year_month.split("-")
    return f"{MESES_PT[int(month) - 1]} de {year}"

def shift_month(year_month: str, delta: int) -> str:
    """Soma/subtrai `delta` meses de uma string 'YYYY-MM'."""
    year, month = map(int, year_month.split("-"))
    idx = (year * 12 + (month - 1)) + delta
    new_year, new_month = divmod(idx, 12)
    return f"{new_year:04d}-{new_month + 1:02d}"

# ── Funções de Comunicação com a Nuvem (Firebase) ───────────────────────────
def get_transactions():
    try:
        response = requests.get(f"{FIREBASE_URL}/transactions.json", timeout=5)
        data = response.json()
        if not data:
            return []
        
        tx_list = []
        for key, value in data.items():
            try:
                tx_list.append({
                    "id": key,
                    "type": value.get("type", "Gasto"),
                    "amount": float(value.get("amount", 0.0)),
                    "category": value.get("category", "Outros"),
                    "date": value.get("date", ""),
                    "desc": value.get("desc", ""),
                })
            except (TypeError, ValueError, AttributeError) as item_err:
                print(f"Registro {key} ignorado (dado inválido):", item_err)
                continue
        return sorted(tx_list, key=lambda x: x["date"], reverse=True)
    except Exception as e:
        print("Erro ao buscar transações:", e)
        return []

def add_transaction_db(tx_type, amount, category, date_str, desc):
    try:
        payload = {
            "type": tx_type,
            "amount": amount,
            "category": category,
            "date": date_str,
            "desc": desc,
        }
        requests.post(f"{FIREBASE_URL}/transactions.json", json=payload, timeout=5)
    except Exception as e:
        print("Erro ao adicionar transação:", e)

def delete_transaction_db(tx_id):
    try:
        requests.delete(f"{FIREBASE_URL}/transactions/{tx_id}.json", timeout=5)
    except Exception as e:
        print("Erro ao excluir transação:", e)

def get_categories(tx_type):
    try:
        response = requests.get(f"{FIREBASE_URL}/categories/{tx_type}.json", timeout=3)
        data = response.json()
        if not data:
            return CATEGORIES_CACHE.get(tx_type, ["Outros"])
        
        cats = list(data.values())
        CATEGORIES_CACHE[tx_type] = cats
        return cats
    except Exception as e:
        print("Erro ao buscar categorias:", e)
        return CATEGORIES_CACHE.get(tx_type, ["Outros"])

def add_category_db(tx_type, name):
    try:
        requests.post(f"{FIREBASE_URL}/categories/{tx_type}.json", json=name, timeout=5)
        if name not in CATEGORIES_CACHE[tx_type]:
            CATEGORIES_CACHE[tx_type].append(name)
    except Exception as e:
        print("Erro ao adicionar categoria:", e)

def delete_category_db(tx_type, name):
    try:
        res = requests.get(f"{FIREBASE_URL}/categories/{tx_type}.json", timeout=3).json()
        if res:
            for key, val in res.items():
                if val == name:
                    requests.delete(f"{FIREBASE_URL}/categories/{tx_type}/{key}.json", timeout=3)
                    break
        if name in CATEGORIES_CACHE[tx_type]:
            CATEGORIES_CACHE[tx_type].remove(name)
    except Exception as e:
        print("Erro ao deletar categoria:", e)


# ── Aplicação Principal ─────────────────────────────────────────────────────
def main(page: ft.Page):
    page.title = "Heliban - Controle Financeiro"
    page.theme_mode = ft.ThemeMode.LIGHT

    today = datetime.date.today()
    state = {"current_tab": "Home", "chart_style": "Pizza", "report_month": today.strftime("%Y-%m")}
    selected_date = {"value": datetime.date.today()}

    date_label = ft.Text(datetime.date.today().strftime("%d/%m/%Y"), size=14)

    def on_date_change(e):
        if e.control.value:
            d = e.control.value
            if isinstance(d, datetime.datetime):
                d = d.date()
            selected_date["value"] = d
            date_label.value = d.strftime("%d/%m/%Y")
            page.update()

    date_picker = ft.DatePicker(
        value=datetime.date.today(),
        first_date=datetime.date(2020, 1, 1),
        last_date=datetime.date(2030, 12, 31),
        on_change=on_date_change,
    )


    date_button = ft.OutlinedButton(
        content=ft.Row([ft.Icon(ft.Icons.CALENDAR_TODAY, size=16), date_label], spacing=6, tight=True),
        on_click=lambda e: (None if date_picker.open else page.show_dialog(date_picker)),
        expand=True,
    )

    # ── Diálogo Único Unificado (Garante remoção limpa do overlay) ───────────
    main_dialog = ft.AlertDialog(modal=True, content=ft.Container())

    def present_main_dialog():
        # Se o diálogo já está aberto (ex.: trocando do seletor de tipo para
        # o formulário), só atualiza o conteúdo. show_dialog() levantaria
        # RuntimeError se chamado com o diálogo já aberto.
        if main_dialog.open:
            main_dialog.update()
        else:
            page.show_dialog(main_dialog)

    def close_dialog(e=None):
        page.pop_dialog()

    # Controles reusáveis do formulário
    category_dropdown = ft.Dropdown(label="Categoria", expand=True)
    amount_input = ft.TextField(label="Valor (R$)", keyboard_type=ft.KeyboardType.NUMBER, expand=True)
    desc_input = ft.TextField(label="Descrição / Detalhes", expand=True)
    current_tx_type = {"value": "Gasto"}

    def save_transaction(e):
        if not amount_input.value or not category_dropdown.value:
            return
        try:
            val = float(amount_input.value.replace(",", "."))
        except ValueError:
            return

        tx_type = current_tx_type["value"]
        cat_val = category_dropdown.value
        date_val = selected_date["value"].strftime("%Y-%m-%d")
        desc_val = desc_input.value.strip() or cat_val

        # Fecha o diálogo único
        page.pop_dialog()

        add_transaction_db(tx_type, val, cat_val, date_val, desc_val)
        navigate_to("Home")

    def open_form(tx_type: str):
        current_tx_type["value"] = tx_type
        is_receita = (tx_type == "Receita")

        cats = get_categories(tx_type)
        category_dropdown.options = [ft.dropdown.Option(c) for c in cats]
        category_dropdown.value = cats[0] if cats else None

        selected_date["value"] = datetime.date.today()
        date_label.value = datetime.date.today().strftime("%d/%m/%Y")
        amount_input.value = ""
        desc_input.value = ""

        main_dialog.title = ft.Text(
            f"Nova {'Receita' if is_receita else 'Despesa'}",
            size=18,
            weight=ft.FontWeight.BOLD,
            color="#10B981" if is_receita else "#EF4444"
        )
        main_dialog.content = ft.Column([
            ft.Row([ft.Icon(ft.Icons.GRID_VIEW_ROUNDED, color="#6B7280"), category_dropdown], spacing=8),
            ft.Row([ft.Icon(ft.Icons.ATTACH_MONEY, color="#6B7280"), amount_input], spacing=8),
            ft.Row([ft.Icon(ft.Icons.NOTES, color="#6B7280"), desc_input], spacing=8),
            ft.Column([ft.Text("Data", size=12, color="#6B7280"), date_button], spacing=4),
        ], tight=True, spacing=16, width=300)
        main_dialog.actions = [
            ft.TextButton("Cancelar", on_click=close_dialog),
            ft.FilledButton("Salvar", on_click=save_transaction, style=ft.ButtonStyle(bgcolor="#1E3A8A", color="white")),
        ]
        main_dialog.actions_alignment = ft.MainAxisAlignment.END
        present_main_dialog()

    def open_type_chooser(e=None):
        main_dialog.title = ft.Text("O que deseja lançar?", size=16, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER)
        main_dialog.content = ft.Container(
            content=ft.Row([
                ft.Container(
                    content=ft.Column([
                        ft.Icon(ft.Icons.ARROW_UPWARD, color="white", size=28),
                        ft.Text("Receita", color="white", weight=ft.FontWeight.BOLD),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER, spacing=6),
                    bgcolor="#10B981",
                    padding=15,
                    border_radius=12,
                    expand=True,
                    on_click=lambda e: open_form("Receita"),
                    ink=True,
                ),
                ft.Container(
                    content=ft.Column([
                        ft.Icon(ft.Icons.ARROW_DOWNWARD, color="white", size=28),
                        ft.Text("Gasto", color="white", weight=ft.FontWeight.BOLD),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER, spacing=6),
                    bgcolor="#EF4444",
                    padding=15,
                    border_radius=12,
                    expand=True,
                    on_click=lambda e: open_form("Gasto"),
                    ink=True,
                ),
            ], alignment=ft.MainAxisAlignment.SPACE_EVENLY, spacing=12),
            height=110,
            width=280,
        )
        main_dialog.actions = [ft.TextButton("Cancelar", on_click=close_dialog)]
        main_dialog.actions_alignment = ft.MainAxisAlignment.CENTER
        present_main_dialog()

    # ── Gerenciador de Categorias ─────────────────────────────────────────────
    cat_type_state = {"value": "Gasto"}
    new_cat_input = ft.TextField(label="Nova categoria", expand=True)
    cat_list_col = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)

    def refresh_cat_list():
        cat_list_col.controls.clear()
        t = cat_type_state["value"]
        for cat in get_categories(t):
            cat_name = cat
            cat_list_col.controls.append(
                ft.Row([
                    ft.Text(cat_name, expand=True, size=14),
                    ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE,
                        icon_color="#EF4444",
                        on_click=lambda e, c=cat_name: delete_category(c),
                    ),
                ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
            )
        page.update()

    def add_category(e):
        name = new_cat_input.value.strip()
        t = cat_type_state["value"]
        if name:
            add_category_db(t, name)
            new_cat_input.value = ""
            refresh_cat_list()

    def delete_category(cat_name):
        t = cat_type_state["value"]
        delete_category_db(t, cat_name)
        refresh_cat_list()

    def switch_cat_type(tx_type: str):
        cat_type_state["value"] = tx_type
        refresh_cat_list()

    def open_cat_manager(e=None):
        main_dialog.title = ft.Text("Gerenciar Categorias", weight=ft.FontWeight.BOLD)
        main_dialog.content = ft.Column([
            ft.Row([
                ft.FilledButton("Receita", on_click=lambda e: switch_cat_type("Receita")),
                ft.FilledButton("Gasto", on_click=lambda e: switch_cat_type("Gasto")),
            ], spacing=8),
            ft.Divider(),
            ft.Row([
                new_cat_input,
                ft.IconButton(icon=ft.Icons.ADD_CIRCLE, icon_color="#1E3A8A", on_click=add_category),
            ], spacing=4),
            ft.Container(content=cat_list_col, height=200),
        ], tight=True, spacing=10, width=300)
        main_dialog.actions = [ft.FilledButton("Fechar", on_click=close_dialog)]
        main_dialog.actions_alignment = ft.MainAxisAlignment.END
        present_main_dialog()
        refresh_cat_list()

    # ── Telas ─────────────────────────────────────────────────────────────────
    container = ft.Container(expand=True, padding=15)

    def handle_delete_tx(tx_id):
        delete_transaction_db(tx_id)
        navigate_to(state["current_tab"])

    def build_home():
        current_month = today.strftime("%Y-%m")
        transactions = [t for t in get_transactions() if t["date"][:7] == current_month]
        receitas = sum(t["amount"] for t in transactions if t["type"] == "Receita")
        gastos = sum(t["amount"] for t in transactions if t["type"] == "Gasto")
        saldo = receitas - gastos

        tx_list = [
            ft.ListTile(
                leading=ft.Icon(
                    ft.Icons.ARROW_DOWNWARD if t["type"] == "Gasto" else ft.Icons.ARROW_UPWARD,
                    color="#EF4444" if t["type"] == "Gasto" else "#10B981",
                ),
                title=ft.Text(t["desc"], weight=ft.FontWeight.BOLD),
                subtitle=ft.Text(f"{t['category']} • {t['date']}"),
                trailing=ft.Row([
                    ft.Text(f"R$ {t['amount']:.2f}", color="#EF4444" if t["type"] == "Gasto" else "#10B981", weight=ft.FontWeight.BOLD),
                    ft.IconButton(
                        icon=ft.Icons.DELETE_OUTLINE,
                        icon_size=18,
                        icon_color="#9CA3AF",
                        on_click=lambda e, tid=t["id"]: handle_delete_tx(tid),
                    )
                ], tight=True),
            )
            for t in transactions
        ]

        return ft.Column([
            ft.Row([
                ft.Text("Heliban", size=24, weight=ft.FontWeight.BOLD, color="#1E3A8A"),
                ft.IconButton(icon=ft.Icons.CATEGORY, on_click=open_cat_manager),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Container(
                content=ft.Column([
                    ft.Text(f"Saldo do Mês • {month_label(current_month)}", color="white", size=13),
                    ft.Text(f"R$ {saldo:.2f}", color="white", size=28, weight=ft.FontWeight.BOLD),
                    ft.Row([
                        ft.Column([ft.Text("Receitas (+)", color="#A7F3D0", size=12), ft.Text(f"R$ {receitas:.2f}", color="white", weight=ft.FontWeight.W_600)]),
                        ft.Column([ft.Text("Gastos (-)", color="#FCA5A5", size=12), ft.Text(f"R$ {gastos:.2f}", color="white", weight=ft.FontWeight.W_600)]),
                    ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                ]),
                bgcolor="#1E3A8A", padding=20, border_radius=15,
            ),
            ft.Text(f"Histórico • {month_label(current_month)}", size=16, weight=ft.FontWeight.BOLD),
            ft.Column(controls=tx_list, scroll=ft.ScrollMode.AUTO, expand=True, spacing=5),
        ], expand=True)

    def build_reports():
        all_transactions = get_transactions()
        selected_month = state["report_month"]
        transactions = [t for t in all_transactions if t["date"][:7] == selected_month]
        colors = ["#3B82F6", "#EF4444", "#10B981", "#F59E0B", "#6366F1", "#EC4899", "#8B5CF6"]

        def totals_by_category(tx_type):
            cat_totals = {}
            total = 0.0
            for t in transactions:
                if t["type"] == tx_type:
                    cat_totals[t["category"]] = cat_totals.get(t["category"], 0) + t["amount"]
                    total += t["amount"]
            return cat_totals, total

        gasto_totals, total_gastos = totals_by_category("Gasto")
        receita_totals, total_receitas = totals_by_category("Receita")

        def set_chart_style(style_name):
            state["chart_style"] = style_name
            navigate_to("Reports")

        def change_month(delta):
            state["report_month"] = shift_month(state["report_month"], delta)
            navigate_to("Reports")

        def set_month(year_month):
            state["report_month"] = year_month
            navigate_to("Reports")

        # Meses com transações registradas + mês atual e mês selecionado (garante que sempre apareçam)
        available_months = sorted(
            {t["date"][:7] for t in all_transactions if len(t["date"]) >= 7}
            | {today.strftime("%Y-%m"), selected_month},
            reverse=True,
        )

        month_selector = ft.Row([
            ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, tooltip="Mês anterior", on_click=lambda e: change_month(-1)),
            ft.Dropdown(
                value=selected_month,
                options=[ft.dropdown.Option(key=ym, text=month_label(ym)) for ym in available_months],
                on_select=lambda e: set_month(e.control.value),
                expand=True,
            ),
            ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, tooltip="Próximo mês", on_click=lambda e: change_month(1)),
        ], alignment=ft.MainAxisAlignment.CENTER)

        style_selector = ft.Row([
            ft.TextButton("Gráfico Pizza", icon=ft.Icons.PIE_CHART, on_click=lambda e: set_chart_style("Pizza")),
            ft.TextButton("Gráfico Barras", icon=ft.Icons.BAR_CHART, on_click=lambda e: set_chart_style("Barra")),
        ], alignment=ft.MainAxisAlignment.CENTER)

        def build_chart_view(cat_totals, total, empty_msg):
            if not cat_totals:
                return ft.Container(
                    content=ft.Text(empty_msg, italic=True, color="#6B7280"),
                    alignment=ft.Alignment.CENTER, padding=30
                )

            use_pie = state["chart_style"] == "Pizza" and PieChart is not None and PieChartSection is not None
            if state["chart_style"] == "Pizza" and not use_pie:
                print("[Heliban] Estilo 'Pizza' selecionado, mas PieChart/PieChartSection "
                      "estão indisponíveis (import falhou) — exibindo gráfico de barras como fallback.")

            if use_pie:
                sections = []
                legend_items = []
                for i, (cat, val) in enumerate(cat_totals.items()):
                    color = colors[i % len(colors)]
                    pct = (val / total * 100) if total > 0 else 0
                    sections.append(
                        PieChartSection(value=val, color=color, radius=35, title=f"{pct:.0f}%", title_style=ft.TextStyle(size=11, color="white", weight=ft.FontWeight.BOLD))
                    )
                    legend_items.append(
                        ft.Row([
                            ft.Container(width=12, height=12, bgcolor=color, border_radius=3),
                            ft.Text(cat, size=13, weight=ft.FontWeight.W_500, expand=True),
                            ft.Text(f"R$ {val:.2f} ({pct:.1f}%)", size=13, weight=ft.FontWeight.BOLD),
                        ], spacing=8)
                    )
                return ft.Column([
                    ft.Container(
                        content=PieChart(sections=sections, sections_space=2, center_space_radius=40, expand=True),
                        height=200, alignment=ft.Alignment.CENTER
                    ),
                    ft.Divider(),
                    ft.Column(controls=legend_items, spacing=8)
                ])

            bar_items = []
            for i, (cat, val) in enumerate(cat_totals.items()):
                color = colors[i % len(colors)]
                pct = (val / total) if total > 0 else 0
                bar_items.append(
                    ft.Column([
                        ft.Row([
                            ft.Text(cat, size=13, weight=ft.FontWeight.W_500),
                            ft.Text(f"R$ {val:.2f} ({pct*100:.1f}%)", size=12, color="#6B7280"),
                        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                        ft.ProgressBar(value=pct, color=color, bgcolor="#E5E7EB", height=10),
                    ], spacing=4)
                )
            return ft.Column(controls=bar_items, spacing=14)

        def build_section(label, cat_totals, total, accent_color, empty_msg):
            return ft.Column([
                ft.Container(
                    content=ft.Column([
                        ft.Text(f"{label} do Mês", size=12, color="#6B7280"),
                        ft.Text(f"R$ {total:.2f}", size=22, weight=ft.FontWeight.BOLD, color=accent_color),
                    ]),
                    padding=12, bgcolor="#F3F4F6", border_radius=10
                ),
                ft.Container(height=10),
                build_chart_view(cat_totals, total, empty_msg),
            ], spacing=0)

        return ft.Column([
            ft.Text("Relatório Financeiro", size=20, weight=ft.FontWeight.BOLD),
            month_selector,
            ft.Container(height=6),
            style_selector,
            ft.Container(height=10),
            ft.Text("Despesas", size=16, weight=ft.FontWeight.BOLD, color="#EF4444"),
            build_section("Despesa", gasto_totals, total_gastos, "#EF4444", "Nenhum gasto registrado neste mês."),
            ft.Container(height=24),
            ft.Text("Receitas", size=16, weight=ft.FontWeight.BOLD, color="#10B981"),
            build_section("Receita", receita_totals, total_receitas, "#10B981", "Nenhuma receita registrada neste mês."),
        ], scroll=ft.ScrollMode.AUTO, expand=True)

    def navigate_to(tab_name: str):
        state["current_tab"] = tab_name
        container.content = build_home() if tab_name == "Home" else build_reports()
        page.update()

    page.navigation_bar = ft.NavigationBar(
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.HOME, label="Resumo"),
            ft.NavigationBarDestination(icon=ft.Icons.ANALYTICS, label="Relatórios"),
        ],
        on_change=lambda e: navigate_to("Home" if e.control.selected_index == 0 else "Reports"),
    )

    page.floating_action_button = ft.FloatingActionButton(
        icon=ft.Icons.ADD, bgcolor="#10B981", on_click=open_type_chooser
    )

    container.content = build_home()
    page.add(ft.SafeArea(container, expand=True))


if __name__ == "__main__":
    ft.app(target=main, view=ft.AppView.WEB_BROWSER, port=10000, host="0.0.0.0")
