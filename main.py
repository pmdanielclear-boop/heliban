import os
from datetime import datetime
import requests
import flet as ft

try:
    import flet_charts as ftc
    HAS_CHARTS = True
except ImportError:
    HAS_CHARTS = False

FIREBASE_URL = "https://heliban-default-rtdb.firebaseio.com"

CATEGORY_COLORS = [
    "#1E3A8A", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6",
    "#EC4899", "#06B6D4", "#84CC16", "#F97316", "#6366F1",
]

MONTH_NAMES_PT = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}


def current_ym() -> str:
    return datetime.now().strftime("%Y-%m")


def shift_month(ym: str, delta: int) -> str:
    y, m = map(int, ym.split("-"))
    m += delta
    while m > 12:
        m -= 12
        y += 1
    while m < 1:
        m += 12
        y -= 1
    return f"{y:04d}-{m:02d}"


def month_label(ym: str) -> str:
    y, m = map(int, ym.split("-"))
    return f"{MONTH_NAMES_PT[m]} {y}"


def normalize_date_iso(date_str: str) -> str:
    s = (date_str or "").strip().replace("/", "-")
    parts = s.split("-")
    if len(parts) == 3:
        if len(parts[0]) == 2 and len(parts[2]) == 4:
            return f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"
        if len(parts[0]) == 4:
            return f"{parts[0]}-{parts[1].zfill(2)}-{parts[2].zfill(2)}"
    return datetime.now().strftime("%Y-%m-%d")


def format_date_br(date_str: str) -> str:
    iso = normalize_date_iso(date_str)
    y, m, d = iso.split("-")
    return f"{d}-{m}-{y}"


# ── Acesso ao Firebase Realtime Database ──────────────────────────────────────
def get_transactions():
    try:
        res = requests.get(f"{FIREBASE_URL}/transactions.json", timeout=10)
        data = res.json()
        if not data or not isinstance(data, dict):
            return []
        txs = []
        for tid, item in data.items():
            if not isinstance(item, dict):
                continue
            txs.append({
                "id": tid,
                "type": item.get("type") or item.get("tipo") or "Gasto",
                "desc": item.get("desc") or item.get("descricao") or "",
                "amount": float(item.get("amount") or item.get("valor") or 0.0),
                "category": item.get("category") or item.get("categoria") or "Outros",
                "date": normalize_date_iso(item.get("date") or item.get("data") or ""),
            })
        txs.sort(key=lambda x: x["date"], reverse=True)
        return txs
    except Exception:
        return []


def add_transaction(tx_data: dict):
    res = requests.post(f"{FIREBASE_URL}/transactions.json", json=tx_data, timeout=10)
    res.raise_for_status()


def update_transaction(tid: str, tx_data: dict):
    res = requests.put(f"{FIREBASE_URL}/transactions/{tid}.json", json=tx_data, timeout=10)
    res.raise_for_status()


def delete_transaction(tid: str):
    res = requests.delete(f"{FIREBASE_URL}/transactions/{tid}.json", timeout=10)
    res.raise_for_status()


def get_categories_raw():
    try:
        res = requests.get(f"{FIREBASE_URL}/categories.json", timeout=10)
        data = res.json()
        if not data or not isinstance(data, dict):
            return []

        items = []
        for cid, obj in data.items():
            # Formato de grupos antigos: "Gasto": {...} e "Receita": {...}
            if cid in ("Gasto", "Receita"):
                if isinstance(obj, list):
                    for idx, name in enumerate(obj):
                        items.append({"id": f"{cid}_{idx}", "name": str(name), "type": cid, "legacy_list": True})
                elif isinstance(obj, dict):
                    for sub_id, sub_obj in obj.items():
                        cname = sub_obj.get("name") or sub_obj.get("nome") or str(sub_obj) if isinstance(sub_obj, dict) else str(sub_obj)
                        items.append({"id": f"{cid}/{sub_id}", "name": cname, "type": cid, "legacy_list": False})
                continue

            # Formato novo salvo pelo app: "-P9B...": {"name": "...", "type": "Gasto/Receita"}
            if isinstance(obj, dict):
                cname = obj.get("name") or obj.get("nome") or obj.get("category") or cid
                ctype = obj.get("type") or obj.get("tipo") or "Gasto"
                items.append({"id": cid, "name": str(cname), "type": str(ctype), "legacy_list": False})
            elif isinstance(obj, str):
                items.append({"id": cid, "name": obj, "type": "Gasto", "legacy_list": False})
        return items
    except Exception:
        return []


def get_categories_by_type():
    items = get_categories_raw()
    gastos = [i["name"] for i in items if i["type"].lower().startswith("gast") or i["type"].lower().startswith("desp")]
    receitas = [i["name"] for i in items if i["type"].lower().startswith("rec")]
    return {
        "Gasto": gastos if gastos else ["Alimentação", "Transporte", "Moradia", "Lazer", "Saúde", "Outros"],
        "Receita": receitas if receitas else ["Salário", "Freelance", "Vendas", "Investimentos", "Outros"],
    }


def add_category_firebase(name: str, ctype: str):
    res = requests.post(f"{FIREBASE_URL}/categories.json", json={"name": name, "type": ctype}, timeout=10)
    res.raise_for_status()


def delete_category_firebase(cat_item: dict):
    if cat_item.get("legacy_list"):
        cats = get_categories_by_type()
        ctype = cat_item["type"]
        if cat_item["name"] in cats[ctype]:
            cats[ctype].remove(cat_item["name"])
        res = requests.put(f"{FIREBASE_URL}/categories.json", json=cats, timeout=10)
        res.raise_for_status()
    else:
        res = requests.delete(f"{FIREBASE_URL}/categories/{cat_item['id']}.json", timeout=10)
        res.raise_for_status()


# ── Aplicação Principal ───────────────────────────────────────────────────────
def main(page: ft.Page):
    page.title = "Heliban - Controle Financeiro"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = "#F3F4F6"
    page.padding = 0

    state = {
        "tab": 0,
        "selected_ym": current_ym(),
        "report_type": "Gasto",
        "chart_mode": "pizza",
        "filter_category": None,
        "filter_type": None,
    }

    main_dialog = ft.AlertDialog(modal=True, content=ft.Container())

    def present_main_dialog():
        if main_dialog.open:
            main_dialog.update()
        else:
            page.show_dialog(main_dialog)

    def close_dialog(e=None):
        if main_dialog.open:
            page.pop_dialog()

    def show_snack(msg: str, color: str = "#10B981"):
        snack = ft.SnackBar(ft.Text(msg, color="white"), bgcolor=color)
        try:
            page.open(snack)
        except Exception:
            page.snack_bar = snack
            snack.open = True
            page.update()

    # ── Janela "O que deseja lançar?" (ao clicar no botão +) ──────────────────
    def open_type_selector(e=None):
        main_dialog.title = ft.Text("O que deseja lançar?", weight=ft.FontWeight.BOLD, size=18)
        main_dialog.content = ft.Column(
            [
                ft.Text("Escolha o tipo de movimentação:", size=13, color="#6B7280"),
                ft.Row(
                    [
                        ft.FilledButton(
                            "Receita",
                            icon=ft.Icons.ARROW_UPWARD,
                            expand=True,
                            on_click=lambda ev: open_form("Receita"),
                            style=ft.ButtonStyle(bgcolor="#10B981", color="white", padding=16),
                        ),
                        ft.FilledButton(
                            "Gasto",
                            icon=ft.Icons.ARROW_DOWNWARD,
                            expand=True,
                            on_click=lambda ev: open_form("Gasto"),
                            style=ft.ButtonStyle(bgcolor="#EF4444", color="white", padding=16),
                        ),
                    ],
                    spacing=12,
                ),
            ],
            tight=True,
            spacing=14,
            width=300,
        )
        main_dialog.actions = [
            ft.TextButton("Cancelar", on_click=close_dialog),
        ]
        main_dialog.actions_alignment = ft.MainAxisAlignment.END
        present_main_dialog()

    # ── Formulário de Novo / Editar Lançamento ────────────────────────────────
    def open_form(tx_type: str, edit_tx: dict = None):
        cats = get_categories_by_type()
        cat_options = cats.get(tx_type, ["Outros"])
        is_edit = edit_tx is not None

        initial_cat = edit_tx["category"] if is_edit else (cat_options[0] if cat_options else "Outros")
        if initial_cat not in cat_options:
            cat_options = cat_options + [initial_cat]

        initial_iso = normalize_date_iso(edit_tx["date"]) if is_edit else datetime.now().strftime("%Y-%m-%d")
        selected_date_holder = {"iso": initial_iso}

        amount_field = ft.TextField(
            label="Valor (R$)",
            value=f"{edit_tx['amount']:.2f}" if is_edit else "",
            keyboard_type=ft.KeyboardType.NUMBER,
            autofocus=True,
        )
        desc_field = ft.TextField(
            label="Descrição (opcional)",
            value=edit_tx["desc"] if is_edit else "",
        )
        cat_dropdown = ft.Dropdown(
            label="Categoria",
            value=initial_cat,
            options=[ft.dropdown.Option(c) for c in cat_options],
        )

        date_text = ft.Text(
            f"Data: {format_date_br(initial_iso)}",
            size=14,
            weight=ft.FontWeight.W_500,
            color="#1F2937",
        )

        def on_date_picked(e):
            if e.control.value:
                picked = e.control.value
                selected_date_holder["iso"] = picked.strftime("%Y-%m-%d")
                date_text.value = f"Data: {picked.strftime('%d-%m-%Y')}"
                page.update()

        y_init, m_init, d_init = map(int, initial_iso.split("-"))
        date_picker = ft.DatePicker(
            first_date=datetime(2020, 1, 1),
            last_date=datetime(2035, 12, 31),
            value=datetime(y_init, m_init, d_init),
            on_change=on_date_picked,
        )

        def trigger_date_picker(e):
            try:
                page.open(date_picker)
            except Exception:
                if date_picker not in page.overlay:
                    page.overlay.append(date_picker)
                date_picker.open = True
                page.update()

        date_selector_box = ft.Container(
            content=ft.Row(
                [
                    ft.Row([
                        ft.Icon(ft.Icons.CALENDAR_MONTH, color="#1E3A8A", size=20),
                        date_text,
                    ], spacing=10),
                    ft.Text("Alterar", color="#1E3A8A", size=12, weight=ft.FontWeight.BOLD),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            border=ft.Border.all(1, "#9CA3AF"),
            border_radius=8,
            padding=ft.Padding.symmetric(horizontal=12, vertical=14),
            ink=True,
            on_click=trigger_date_picker,
        )

        error_label = ft.Text("", color="#EF4444", size=12, visible=False)

        save_btn = ft.FilledButton(
            "Salvar",
            style=ft.ButtonStyle(
                bgcolor="#EF4444" if tx_type == "Gasto" else "#10B981",
                color="white",
            ),
        )

        def save_transaction(e):
            raw_val = (amount_field.value or "").replace("R$", "").replace(",", ".").strip()
            try:
                val = float(raw_val)
            except ValueError:
                error_label.value = "Digite um valor numérico válido."
                error_label.visible = True
                page.update()
                return

            if val <= 0:
                error_label.value = "O valor deve ser maior que zero."
                error_label.visible = True
                page.update()
                return

            chosen_cat = cat_dropdown.value or "Outros"
            desc = (desc_field.value or "").strip() or chosen_cat
            iso_date = selected_date_holder["iso"]

            save_btn.text = "Salvando..."
            save_btn.disabled = True
            error_label.visible = False
            page.update()

            payload = {
                "type": tx_type,
                "desc": desc,
                "amount": round(val, 2),
                "category": chosen_cat,
                "date": iso_date,
            }

            try:
                if is_edit:
                    update_transaction(edit_tx["id"], payload)
                else:
                    add_transaction(payload)
            except Exception as ex:
                save_btn.text = "Salvar"
                save_btn.disabled = False
                error_label.value = f"Erro de conexão: {ex}"
                error_label.visible = True
                page.update()
                return

            state["selected_ym"] = iso_date[:7]
            close_dialog()
            render_view()
            show_snack("Lançamento atualizado!" if is_edit else "Lançamento salvo com sucesso!")

        save_btn.on_click = save_transaction

        main_dialog.title = ft.Text(
            f"{'Editar' if is_edit else 'Novo'} {tx_type}",
            weight=ft.FontWeight.BOLD,
            color="#EF4444" if tx_type == "Gasto" else "#10B981",
        )
        main_dialog.content = ft.Column(
            [amount_field, desc_field, cat_dropdown, date_selector_box, error_label],
            tight=True,
            spacing=12,
            width=320,
        )
        main_dialog.actions = [
            ft.TextButton("Cancelar", on_click=close_dialog),
            save_btn,
        ]
        main_dialog.actions_alignment = ft.MainAxisAlignment.END
        present_main_dialog()

    def handle_delete_tx(tid: str):
        try:
            delete_transaction(tid)
            render_view()
            show_snack("Lançamento excluído.", "#6B7280")
        except Exception:
            show_snack("Erro ao excluir. Verifique sua conexão.", "#EF4444")

    # ── Tela 1: Resumo ────────────────────────────────────────────────────────
    def build_summary_view():
        ym = state["selected_ym"]
        all_transactions = get_transactions()
        month_transactions = [t for t in all_transactions if t["date"][:7] == ym]

        receitas = sum(t["amount"] for t in month_transactions if t["type"] == "Receita")
        gastos = sum(t["amount"] for t in month_transactions if t["type"] == "Gasto")
        saldo = receitas - gastos

        def change_month(delta: int):
            state["selected_ym"] = shift_month(state["selected_ym"], delta)
            state["filter_category"] = None
            state["filter_type"] = None
            render_view()

        month_selector = ft.Container(
            content=ft.Row(
                [
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_LEFT,
                        icon_color="#1E3A8A",
                        on_click=lambda e: change_month(-1),
                    ),
                    ft.Text(
                        month_label(ym),
                        size=16,
                        weight=ft.FontWeight.BOLD,
                        color="#1E3A8A",
                    ),
                    ft.IconButton(
                        icon=ft.Icons.CHEVRON_RIGHT,
                        icon_color="#1E3A8A",
                        on_click=lambda e: change_month(1),
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            bgcolor="white",
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
        )

        balance_card = ft.Container(
            content=ft.Column(
                [
                    ft.Text("Saldo do Mês", color="white70", size=13),
                    ft.Text(f"R$ {saldo:.2f}", color="white", size=28, weight=ft.FontWeight.BOLD),
                    ft.Divider(color="white24", height=12),
                    ft.Row(
                        [
                            ft.Column([
                                ft.Text("Receitas", color="white70", size=12),
                                ft.Text(f"+ R$ {receitas:.2f}", color="#6EE7B7", size=15, weight=ft.FontWeight.BOLD),
                            ]),
                            ft.Column([
                                ft.Text("Gastos", color="white70", size=12),
                                ft.Text(f"- R$ {gastos:.2f}", color="#FCA5A5", size=15, weight=ft.FontWeight.BOLD),
                            ], horizontal_alignment=ft.CrossAxisAlignment.END),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                ],
                spacing=6,
            ),
            bgcolor="#1E3A8A",
            border_radius=16,
            padding=18,
        )

        dup_counts = {}
        for t in month_transactions:
            sig = (t["date"], t["type"], t["category"], round(t["amount"], 2))
            dup_counts[sig] = dup_counts.get(sig, 0) + 1

        f_cat = state["filter_category"]
        f_type = state["filter_type"]
        if f_cat:
            displayed_transactions = [
                t for t in month_transactions
                if t["category"] == f_cat and (f_type is None or t["type"] == f_type)
            ]
        else:
            displayed_transactions = month_transactions

        def clear_filter(e):
            state["filter_category"] = None
            state["filter_type"] = None
            render_view()

        filter_banner = ft.Container(visible=False)
        if f_cat:
            filter_banner = ft.Container(
                content=ft.Row(
                    [
                        ft.Text(f"Filtro: {f_cat}", size=13, weight=ft.FontWeight.BOLD, color="#1E3A8A"),
                        ft.TextButton("Limpar", on_click=clear_filter),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                bgcolor="#DBEAFE",
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=12, vertical=4),
            )

        tx_list = []
        for t in displayed_transactions:
            sig = (t["date"], t["type"], t["category"], round(t["amount"], 2))
            is_duplicate = dup_counts.get(sig, 0) > 1
            date_br = format_date_br(t["date"])

            subtitle_text = f"{t['category']} • {date_br}"
            if is_duplicate:
                subtitle_text += " • Possível duplicidade"

            tx_card = ft.Container(
                content=ft.ListTile(
                    leading=ft.Icon(
                        ft.Icons.ARROW_DOWNWARD if t["type"] == "Gasto" else ft.Icons.ARROW_UPWARD,
                        color="#EF4444" if t["type"] == "Gasto" else "#10B981",
                    ),
                    title=ft.Text(
                        t["desc"],
                        weight=ft.FontWeight.BOLD,
                        color="#B91C1C" if is_duplicate else None,
                    ),
                    subtitle=ft.Text(
                        subtitle_text,
                        color="#DC2626" if is_duplicate else None,
                    ),
                    trailing=ft.Row(
                        [
                            ft.Text(
                                f"R$ {t['amount']:.2f}",
                                color="#B91C1C" if is_duplicate else ("#EF4444" if t["type"] == "Gasto" else "#10B981"),
                                weight=ft.FontWeight.BOLD,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.EDIT_OUTLINED,
                                icon_size=18,
                                icon_color="#1E3A8A",
                                tooltip="Editar lançamento",
                                on_click=lambda e, tx=t: open_form(tx["type"], tx),
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DELETE_OUTLINE,
                                icon_size=18,
                                icon_color="#9CA3AF",
                                tooltip="Excluir lançamento",
                                on_click=lambda e, tid=t["id"]: handle_delete_tx(tid),
                            ),
                        ],
                        tight=True,
                        spacing=0,
                    ),
                ),
                bgcolor="#FEE2E2" if is_duplicate else None,
                border=ft.Border.all(1, "#EF4444") if is_duplicate else None,
                border_radius=10 if is_duplicate else 0,
            )
            tx_list.append(tx_card)

        if not tx_list:
            tx_list.append(
                ft.Container(
                    content=ft.Text("Nenhum lançamento encontrado neste período.", color="#6B7280"),
                    alignment=ft.Alignment.CENTER,
                    padding=24,
                )
            )

        history_card = ft.Container(
            content=ft.Column(
                [
                    ft.Text("Lançamentos do Mês", size=15, weight=ft.FontWeight.BOLD, color="#1F2937"),
                    filter_banner,
                    ft.Column(tx_list, spacing=4),
                ],
                spacing=8,
            ),
            bgcolor="white",
            border_radius=16,
            padding=14,
            margin=ft.Margin.only(bottom=72),
        )

        return ft.Column(
            [month_selector, balance_card, history_card],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ── Tela 2: Relatórios ────────────────────────────────────────────────────
    def build_reports_view():
        ym = state["selected_ym"]
        r_type = state["report_type"]
        c_mode = state["chart_mode"]

        all_transactions = get_transactions()
        filtered = [t for t in all_transactions if t["date"][:7] == ym and t["type"] == r_type]

        totals_by_cat = {}
        for t in filtered:
            totals_by_cat[t["category"]] = totals_by_cat.get(t["category"], 0.0) + t["amount"]

        sorted_cats = sorted(totals_by_cat.items(), key=lambda x: x[1], reverse=True)
        grand_total = sum(v for _, v in sorted_cats)

        def set_report_type(val: str):
            state["report_type"] = val
            render_view()

        def set_chart_mode(val: str):
            state["chart_mode"] = val
            render_view()

        def change_month(delta: int):
            state["selected_ym"] = shift_month(state["selected_ym"], delta)
            render_view()

        def go_to_category_history(cat_name: str):
            state["filter_category"] = cat_name
            state["filter_type"] = r_type
            state["tab"] = 0
            nav_bar.selected_index = 0
            render_view()

        month_selector = ft.Container(
            content=ft.Row(
                [
                    ft.IconButton(icon=ft.Icons.CHEVRON_LEFT, icon_color="#1E3A8A", on_click=lambda e: change_month(-1)),
                    ft.Text(month_label(ym), size=16, weight=ft.FontWeight.BOLD, color="#1E3A8A"),
                    ft.IconButton(icon=ft.Icons.CHEVRON_RIGHT, icon_color="#1E3A8A", on_click=lambda e: change_month(1)),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            bgcolor="white",
            border_radius=12,
            padding=ft.Padding.symmetric(horizontal=8, vertical=2),
        )

        type_buttons = ft.Row(
            [
                ft.FilledButton(
                    "Gastos",
                    expand=True,
                    on_click=lambda e: set_report_type("Gasto"),
                    style=ft.ButtonStyle(
                        bgcolor="#EF4444" if r_type == "Gasto" else "#E5E7EB",
                        color="white" if r_type == "Gasto" else "#374151",
                    ),
                ),
                ft.FilledButton(
                    "Receitas",
                    expand=True,
                    on_click=lambda e: set_report_type("Receita"),
                    style=ft.ButtonStyle(
                        bgcolor="#10B981" if r_type == "Receita" else "#E5E7EB",
                        color="white" if r_type == "Receita" else "#374151",
                    ),
                ),
            ],
            spacing=10,
        )

        mode_buttons = ft.Row(
            [
                ft.OutlinedButton(
                    "Gráfico Pizza",
                    icon=ft.Icons.PIE_CHART,
                    expand=True,
                    on_click=lambda e: set_chart_mode("pizza"),
                    style=ft.ButtonStyle(
                        bgcolor="#DBEAFE" if c_mode == "pizza" else "white",
                    ),
                ),
                ft.OutlinedButton(
                    "Gráfico Barras",
                    icon=ft.Icons.BAR_CHART,
                    expand=True,
                    on_click=lambda e: set_chart_mode("barras"),
                    style=ft.ButtonStyle(
                        bgcolor="#DBEAFE" if c_mode == "barras" else "white",
                    ),
                ),
            ],
            spacing=10,
        )

        chart_area = []
        if not sorted_cats:
            chart_area.append(
                ft.Container(
                    content=ft.Text("Sem dados para exibir neste mês.", color="#6B7280"),
                    alignment=ft.Alignment.CENTER,
                    padding=30,
                )
            )
        else:
            if c_mode == "pizza" and HAS_CHARTS:
                sections = []
                for idx, (cat, val) in enumerate(sorted_cats):
                    pct = (val / grand_total) * 100
                    color = CATEGORY_COLORS[idx % len(CATEGORY_COLORS)]
                    sections.append(
                        ftc.PieChartSection(
                            value=val,
                            title=f"{pct:.0f}%",
                            color=color,
                            radius=65,
                            title_style=ft.TextStyle(size=12, weight=ft.FontWeight.BOLD, color="white"),
                        )
                    )
                chart_area.append(
                    ft.Container(
                        content=ftc.PieChart(
                            sections=sections,
                            sections_space=2,
                            center_space_radius=35,
                            height=210,
                        ),
                        alignment=ft.Alignment.CENTER,
                    )
                )

            for idx, (cat, val) in enumerate(sorted_cats):
                pct = (val / grand_total) * 100
                color = CATEGORY_COLORS[idx % len(CATEGORY_COLORS)]

                row_items = [
                    ft.Row(
                        [
                            ft.Row([
                                ft.Container(width=12, height=12, bgcolor=color, border_radius=6),
                                ft.Text(cat, weight=ft.FontWeight.BOLD, size=14),
                            ], spacing=8),
                            ft.Text(f"R$ {val:.2f} ({pct:.1f}%)", size=13, color="#374151", weight=ft.FontWeight.W_500),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    )
                ]

                if c_mode == "barras" or not HAS_CHARTS:
                    row_items.append(
                        ft.ProgressBar(value=val / grand_total, color=color, bgcolor="#E5E7EB", height=8)
                    )

                chart_area.append(
                    ft.Container(
                        content=ft.Column(row_items, spacing=6),
                        padding=ft.Padding.symmetric(vertical=8, horizontal=8),
                        border_radius=8,
                        ink=True,
                        on_click=lambda e, c=cat: go_to_category_history(c),
                    )
                )

        report_card = ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(f"Total ({r_type}s)", size=14, color="#6B7280"),
                            ft.Text(
                                f"R$ {grand_total:.2f}",
                                size=18,
                                weight=ft.FontWeight.BOLD,
                                color="#EF4444" if r_type == "Gasto" else "#10B981",
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Divider(),
                    ft.Text("Toque em uma categoria para ver os lançamentos:", size=12, color="#6B7280"),
                    ft.Column(chart_area, spacing=6),
                ],
                spacing=10,
            ),
            bgcolor="white",
            border_radius=16,
            padding=16,
            margin=ft.Margin.only(bottom=72),
        )

        return ft.Column(
            [month_selector, type_buttons, mode_buttons, report_card],
            spacing=12,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ── Tela 3: Categorias ────────────────────────────────────────────────────
    def build_categories_view():
        raw_cats = get_categories_raw()
        new_cat_field = ft.TextField(label="Nova categoria", expand=True)
        cat_type_dropdown = ft.Dropdown(
            value="Gasto",
            width=120,
            options=[ft.dropdown.Option("Gasto"), ft.dropdown.Option("Receita")],
        )
        cat_status = ft.Text("", size=12, color="#EF4444", visible=False)

        def handle_add_cat(e):
            name = (new_cat_field.value or "").strip()
            ctype = cat_type_dropdown.value or "Gasto"
            if not name:
                cat_status.value = "Digite o nome da categoria."
                cat_status.color = "#EF4444"
                cat_status.visible = True
                page.update()
                return

            exists = any(
                c["name"].strip().lower() == name.lower()
                and (
                    (ctype == "Gasto" and (c["type"].lower().startswith("gast") or c["type"].lower().startswith("desp")))
                    or (ctype == "Receita" and c["type"].lower().startswith("rec"))
                )
                for c in raw_cats
            )
            if exists:
                cat_status.value = f"A categoria '{name}' já existe."
                cat_status.color = "#F59E0B"
                cat_status.visible = True
                page.update()
                return

            try:
                add_category_firebase(name, ctype)
                new_cat_field.value = ""
                cat_status.visible = False
                render_view()
                show_snack(f"Categoria '{name}' adicionada!")
            except Exception as ex:
                cat_status.value = f"Erro ao salvar no Firebase: {ex}"
                cat_status.color = "#EF4444"
                cat_status.visible = True
                page.update()

        def handle_remove_cat(item: dict):
            try:
                delete_category_firebase(item)
                render_view()
                show_snack(f"Categoria '{item['name']}' removida.", "#6B7280")
            except Exception as ex:
                cat_status.value = f"Erro ao remover: {ex}"
                cat_status.color = "#EF4444"
                cat_status.visible = True
                page.update()

        def make_cat_section(title: str, is_gasto: bool, color: str):
            filtered_items = [
                c for c in raw_cats
                if (c["type"].lower().startswith("gast") or c["type"].lower().startswith("desp")) == is_gasto
            ]
            chips = [
                ft.Chip(
                    label=ft.Text(c["name"]),
                    on_delete=lambda e, item=c: handle_remove_cat(item),
                )
                for c in filtered_items
            ]
            return ft.Container(
                content=ft.Column(
                    [
                        ft.Text(title, size=15, weight=ft.FontWeight.BOLD, color=color),
                        ft.Row(chips, wrap=True, spacing=8),
                    ],
                    spacing=10,
                ),
                bgcolor="white",
                border_radius=16,
                padding=16,
            )

        add_card = ft.Container(
            content=ft.Column(
                [
                    ft.Text("Adicionar Categoria", size=15, weight=ft.FontWeight.BOLD),
                    ft.Row([new_cat_field, cat_type_dropdown], spacing=8),
                    cat_status,
                    ft.FilledButton(
                        "Cadastrar",
                        icon=ft.Icons.ADD,
                        on_click=handle_add_cat,
                        style=ft.ButtonStyle(bgcolor="#1E3A8A", color="white"),
                    ),
                ],
                spacing=10,
            ),
            bgcolor="white",
            border_radius=16,
            padding=16,
        )

        return ft.Column(
            [
                add_card,
                make_cat_section("Categorias de Gastos", True, "#EF4444"),
                make_cat_section("Categorias de Receitas", False, "#10B981"),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    # ── Navegação Principal + Botão Flutuante (+) ─────────────────────────────
    body_container = ft.Container(padding=16, expand=True)

    def render_view():
        idx = state["tab"]
        if idx == 0:
            body_container.content = build_summary_view()
        elif idx == 1:
            body_container.content = build_reports_view()
        else:
            body_container.content = build_categories_view()
        page.update()

    def on_nav_change(e):
        state["tab"] = e.control.selected_index
        render_view()

    nav_bar = ft.NavigationBar(
        selected_index=0,
        on_change=on_nav_change,
        bgcolor="white",
        destinations=[
            ft.NavigationBarDestination(icon=ft.Icons.HOME_OUTLINED, selected_icon=ft.Icons.HOME, label="Resumo"),
            ft.NavigationBarDestination(icon=ft.Icons.PIE_CHART_OUTLINE, selected_icon=ft.Icons.PIE_CHART, label="Relatórios"),
            ft.NavigationBarDestination(icon=ft.Icons.CATEGORY_OUTLINED, selected_icon=ft.Icons.CATEGORY, label="Categorias"),
        ],
    )

    page.floating_action_button = ft.FloatingActionButton(
        icon=ft.Icons.ADD,
        bgcolor="#1E3A8A",
        foreground_color="white",
        on_click=open_type_selector,
    )

    page.appbar = ft.AppBar(
        title=ft.Text("Heliban", color="white", weight=ft.FontWeight.BOLD),
        bgcolor="#1E3A8A",
        center_title=True,
    )
    page.navigation_bar = nav_bar
    page.add(body_container)
    render_view()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8550))
    ft.run(main, host="0.0.0.0", port=port)
