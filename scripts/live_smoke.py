#!/usr/bin/env python3
"""Post-deploy smoke: escopo, integridade, WhatsApp, a11y e UX."""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from urllib.parse import urljoin
from personnel_pipeline import validate_chiefs
from site_audit import (APP_REF, CONTACTS_REF, CSS_REF, DATA_REF, EXPECTED_ACTIVE,
                        EXPECTED_CLEAR, EXPECTED_CTPM, EXPECTED_RECALLED,
                        EXPECTED_CHIEFS, EXPECTED_RECALLED_CHIEFS)

BASE = "https://ricmurtapsicologia.github.io/efetivoDAI2/"
RANKS = ["Sd/Cb","Sgt/SubTen","Ten","Cap","Maj","Ten-Cel"]
BANNED = [
    "BGBM a localizar","Ato de movimentação","A vincular","A localizar",
    "base interna autorizada","neutralizados na camada executiva",
    "Rastreabilidade: data/período da evidência a recuperar","addTrace(",
    "DAI2_EMAILS","DAI2_BIRTHDAYS","mailto:"
]


def fetch(path, timeout=20):
    url = urljoin(BASE, path)
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(url + sep + f"smoke={int(time.time())}", headers={"User-Agent":"DAI2-live-smoke/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return int(response.status), response.read().decode("utf-8")


def fetch_status(path, timeout=20):
    try:
        status, _ = fetch(path, timeout=timeout)
        return status
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except Exception:
        return 0


def assignment(text, name):
    match = re.search(rf"window\.{re.escape(name)}\s*=\s*(.*?);(?:\r?\n|$)", text, re.S)
    if not match:
        raise AssertionError(name)
    return json.loads(match.group(1))


def normalize_phone(raw):
    digits = re.sub(r'\D', '', str(raw or ''))
    if digits.startswith('55') and len(digits) >= 12:
        digits = digits[2:]
    if len(digits) == 10:
        digits = digits[:2] + '9' + digits[2:]
    return '55' + digits if len(digits) == 11 else ''


def classify(rank):
    value = str(rank or '').lower().replace('º','').strip()
    if 'ten cel' in value or 'ten-cel' in value or value == 'cel': return 'Ten-Cel'
    if value.startswith('maj'): return 'Maj'
    if value.startswith('cap'): return 'Cap'
    if 'sub ten' in value or 'subten' in value or 'sgt' in value: return 'Sgt/SubTen'
    if 'ten' in value: return 'Ten'
    if value.startswith('cb') or value.startswith('sd'): return 'Sd/Cb'
    return None


def main():
    last = None
    for _ in range(30):
        try:
            status, index = fetch("")
            if status == 200 and all(ref in index for ref in (DATA_REF, CONTACTS_REF, APP_REF, CSS_REF, 'class="banner"')):
                break
        except Exception as exc:
            last = exc
        time.sleep(5)
    else:
        print(f"FAIL: Pages não convergiu para interface 2.7.0: {last}")
        return 1

    index_status, index = fetch("")
    data_status, data = fetch(DATA_REF)
    contacts_status, contacts_text = fetch(CONTACTS_REF)
    tpb_status, tpb_text = fetch("data/tpb.js?v=2026.10.23.2")
    app_status, app = fetch(APP_REF)
    css_status, css = fetch(CSS_REF)
    hero_status, hero_text = fetch("assets/hero-source.json")

    ddqod = assignment(data, "DAI2_DDQOD")
    personnel = assignment(data, "DAI2_PERSONNEL")
    contacts = assignment(contacts_text, "DAI2_CONTACTS")
    contacts_meta = assignment(contacts_text, "DAI2_CONTACTS_META")
    tpb_meta = assignment(tpb_text, "DAI_TPB_META")
    tpb_rows = assignment(tpb_text, "DAI_TPB_ROWS")
    hero_meta = json.loads(hero_text)

    planned = sum(sum(int(grades.get(rank,0) or 0) for rank in RANKS) for grades in ddqod.values())
    by_org = Counter(person["org"] for person in personnel)
    claro = 0
    excess = 0
    for org, grades in ddqod.items():
        existing = Counter(classify(person["rank"]) for person in personnel if person["org"] == org)
        for rank in RANKS:
            planned_rank = int(grades.get(rank,0) or 0)
            existing_rank = int(existing.get(rank,0) or 0)
            claro += max(planned_rank-existing_rank, 0)
            if org != "SEMAD":
                excess += max(existing_rank-planned_rank, 0)

    chiefs = [p for p in personnel if p.get("chefe") is True]
    names = {person['name'] for person in personnel}
    contact_names = set(contacts)
    valid_contacts = all(normalize_phone(raw) for raw in contacts.values())
    silvana_phone = normalize_phone(contacts.get('Silvana Tiengo'))
    hero_id = 'photo-1778876087506-47da0c3e6d98'
    frontend = index + "\n" + app + "\n" + contacts_text + "\n" + tpb_text
    ctpm_planned = sum(int(ddqod["CTPM"].get(rank,0) or 0) for rank in RANKS)

    tests = [
      ("01 URL pública responde HTTP 200", index_status == 200),
      ("02 layout original: splash presente", 'id="splash"' in index),
      ("03 layout original: onboarding presente", 'id="onboarding"' in index),
      ("04 hero corporativo governado presente", hero_id in css and hero_status == 200 and hero_id in hero_meta.get('image_url','')),
      ("05 layout original: container presente", 'class="container"' in index),
      ("06 layout original: dados gerais presente", 'class="general-data"' in index),
      ("07 bloco visual de privacidade removido", 'birthdayPanel' not in index and 'Proteção de dados' not in index and 'Privacidade da camada pública' not in index),
      ("08 layout atual: 17 blocos", index.count('class="block"') == 17),
      ("09 redesign estrutural removido", 'mobile-nav' not in index and 'section-card' not in index and 'org-grid' not in index),
      ("10 CSS atualizado", css_status == 200 and CSS_REF in index),
      ("11 app atual: splash preservada em todos os acessos", app_status == 200 and APP_REF in index and 'const splashDelay=localTest?2000:3000' in app and 'setTimeout(showMain,splashDelay)' in app),
      ("12 diretório WhatsApp carregado", contacts_status == 200 and CONTACTS_REF in index and contacts_meta.get('display') == 'public'),
      ("13 cobertura WhatsApp de todo o efetivo", len(contacts) == EXPECTED_ACTIVE and contact_names == names and valid_contacts),
      ("14 WhatsApp direto de Silvana normaliza corretamente", silvana_phone == '5531991743862'),
      ("15 ação WhatsApp direta no app", 'normalizeWhatsApp' in app and 'https://wa.me/${phone}?text=' in app and 'whatsapp-number' in app),
      ("16 e-mail/aniversário não publicados", 'DAI2_EMAILS' not in frontend and 'DAI2_BIRTHDAYS' not in frontend and 'mailto:' not in frontend),
      ("17 texto técnico de claro removido", 'Claro calculado por posto/graduação' not in app),
      ("18 previsto no recorte = 97 e CTPM = 16", planned == 97 and ctpm_planned == 16),
      ("19 efetivo reconciliado", len(personnel) > 0 and sum(by_org.values()) == len(personnel)),
      ("20 SEMAD previsto 0 e extra-DDQOD 1", sum(int(ddqod["SEMAD"].get(rank,0) or 0) for rank in RANKS) == 0 and by_org.get("SEMAD",0) == 1),
      ("21 Silvana está na AFAS", any(person["name"] == "Silvana Tiengo" and person["org"] == "AFAS" for person in personnel)),
      ("22 Claro P/G consistente", claro >= 0 and planned >= claro),
      ("23 excedente P/G consistente", excess >= 0),
      ("24 TPB atual: modal substituiu KPIs legados", tpb_status == 200 and not tpb_rows and 'tpb-current-stat' in app and 'tpb-gauge' not in app),
      ("25 TPB fonte 14/10/2026", tpb_meta.get("current",{}).get("asOf") == "14/10/2026" and tpb_meta.get("current",{}).get("sourceSei") == "151390924"),
      ("26 TPB sem pendências declaradas", tpb_meta.get("current",{}).get("pendingDeclared") == 0 and 'Pendências declaradas' in app),
      ("27 TPB todos os ativos declarados concluintes", 'Todos os militares atualmente em atividade na DAI' in tpb_meta.get("current",{}).get("conclusionLabel","")),
      ("28 indicadores históricos retirados do modal", 'expected' not in tpb_meta and 'tpb-kpis' not in app and 'tpb-summary' not in app),
      ("29 histórico reservado ao arquivo de controle", tpb_meta.get("historicCutoff") == "03/09/2026" and 'Série estatística anterior' in app),
      ("30 a11y/UX/limite estrutural", not any(term in frontend for term in BANNED) and '.innerHTML' not in app and 'prefers-reduced-motion' in css and 'viewport-fit=cover' in index and 'role="dialog"' in index and 'class="skip-link"' in index and 'function trapFocus' in app and 'aria-expanded="false"' in index and not re.search(r'<div class="numbers">\s*Previsto:', index)),
      ("31 módulo gerencial inteiramente removido", 'decisionPanel' not in index and 'insights.js' not in index and 'insights.css' not in index),
      ("32 órgãos e lotações reconciliados", data_status == 200 and DATA_REF in index and len(ddqod) == 17 and len(personnel) == EXPECTED_ACTIVE and set(by_org).issubset(set(ddqod))),
      ("33 frontend sem exportação gerencial", 'window.DAI2_RUNTIME' not in app and 'decision-' not in index),
      ("34 metadados e indicadores coerentes", assignment(data, 'DAI2_META').get('ddqodPlanned') == planned and claro == EXPECTED_CLEAR and excess == 4),
      ("35 lotação do CTPM e de Vespasiano", by_org["CTPM"] == EXPECTED_CTPM and sum(p["org"] == "CTPM" and p.get("subunit") == "Vespasiano" for p in personnel) == 1),
      ("36 reconvocados ativos", sum(p.get("reconvocado") is True for p in personnel) == EXPECTED_RECALLED),
      ("37 uma chefia por órgão externo", len(chiefs) == EXPECTED_CHIEFS and not validate_chiefs(ddqod, personnel)),
      ("38 chefias reconvocadas", sum(p.get("reconvocado") is True for p in chiefs) == EXPECTED_RECALLED_CHIEFS),
      ("39 chefia confirmada do TJMG", any(p["org"] == "TJMG" and p["name"] == "Carlos Eduardo de Oliveira" for p in chiefs)),
      ("40 busca e marcador de chefia", 'id="searchHint"' in index and 'chefe-badge' in app and '.chefe-badge' in css and '#b91c1c' in css.lower()),
    ]

    failed = [name for name, ok in tests if not ok]
    for name, ok in tests:
        print(f"{'PASS' if ok else 'FAIL'} | {name}")
    print(f"RESULTADO: {len(tests)-len(failed)}/{len(tests)}")
    if failed:
        print("FALHAS:")
        for item in failed:
            print("-", item)
        return 1
    print(f"SMOKE PÚBLICO: APROVADO {len(tests)}/{len(tests)} — UI 2.7 e recorte vigente")
    return 0


if __name__ == "__main__":
    sys.exit(main())
