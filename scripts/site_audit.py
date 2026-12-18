#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from personnel_pipeline import CONFIRMED_FLAGS, validate_chiefs

ROOT = Path(__file__).resolve().parents[1]
RANKS = ['Sd/Cb','Sgt/SubTen','Ten','Cap','Maj','Ten-Cel']
ALLOWED_PERSONNEL = {'rank','name','org','subunit',*CONFIRMED_FLAGS}
# Referência independente para os testes da base, da interface e da publicação.
EXPECTED_ACTIVE = 81
EXPECTED_CLEAR = 21
EXPECTED_CTPM = 14
EXPECTED_RECALLED = 27
EXPECTED_CHIEFS = 16
EXPECTED_RECALLED_CHIEFS = 5
DATA_REF = 'data/data.js?v=2026.12.18.6'
CONTACTS_REF = 'data/contacts.js?v=2026.12.18.5'
APP_REF = 'assets/js/app.js?v=2026.12.18.6'
CSS_REF = 'assets/css/main.css?v=2026.12.18.6'
EXPECTED_TPB_STATUS = {'pendingDeclared': 0}
BANNED_FRONTEND = [
    'BGBM a localizar', 'Ato de movimentação', 'A vincular', 'A localizar',
    'base interna autorizada', 'neutralizados na camada executiva',
    'Rastreabilidade: data/período da evidência a recuperar', 'addTrace(',
    'DAI2_EMAILS', 'DAI2_BIRTHDAYS', 'mailto:'
]
FORBIDDEN_PUBLIC_FILES = [
    ROOT/'data'/'emails.js',
    ROOT/'assets'/'js'/'email-actions.js',
]


def extract_assignment(path: Path, variable: str):
    text = path.read_text(encoding='utf-8')
    match = re.search(rf"window\.{re.escape(variable)}\s*=\s*(.*?);(?:\r?\n|$)", text, re.S)
    if not match:
        raise AssertionError(f'{path}: window.{variable} não encontrado')
    return json.loads(match.group(1))


def normalize_phone(raw: str) -> str:
    digits = re.sub(r'\D', '', str(raw or ''))
    if digits.startswith('55') and len(digits) >= 12:
        digits = digits[2:]
    if len(digits) == 10:
        digits = digits[:2] + '9' + digits[2:]
    return '55' + digits if len(digits) == 11 else ''


def classify(rank: str):
    value = str(rank or '').lower().replace('º','').strip()
    if 'ten cel' in value or 'ten-cel' in value or value == 'cel': return 'Ten-Cel'
    if value.startswith('maj'): return 'Maj'
    if value.startswith('cap'): return 'Cap'
    if 'sub ten' in value or 'subten' in value or 'sgt' in value: return 'Sgt/SubTen'
    if 'ten' in value: return 'Ten'
    if value.startswith('cb') or value.startswith('sd'): return 'Sd/Cb'
    return None


def main() -> int:
    errors = []
    data_path = ROOT/'data'/'data.js'
    contacts_path = ROOT/'data'/'contacts.js'
    tpb_path = ROOT/'data'/'tpb.js'
    hero_path = ROOT/'assets'/'hero-source.json'
    index = (ROOT/'index.html').read_text(encoding='utf-8')
    css = (ROOT/'assets'/'css'/'main.css').read_text(encoding='utf-8')
    app = (ROOT/'assets'/'js'/'app.js').read_text(encoding='utf-8')

    try:
        meta = extract_assignment(data_path, 'DAI2_META')
        ddqod = extract_assignment(data_path, 'DAI2_DDQOD')
        personnel = extract_assignment(data_path, 'DAI2_PERSONNEL')
        contacts_meta = extract_assignment(contacts_path, 'DAI2_CONTACTS_META')
        contacts = extract_assignment(contacts_path, 'DAI2_CONTACTS')
        tpb_meta = extract_assignment(tpb_path, 'DAI_TPB_META')
        tpb_rows = extract_assignment(tpb_path, 'DAI_TPB_ROWS')
        hero_meta = json.loads(hero_path.read_text(encoding='utf-8'))
    except Exception as exc:
        print(f'FATAL: {exc}')
        return 1

    for index_row, row in enumerate(personnel, 1):
        extra = set(row) - ALLOWED_PERSONNEL
        if extra:
            errors.append(f'personnel row {index_row}: campos não permitidos {sorted(extra)}')
        for flag in CONFIRMED_FLAGS:
            if flag in row and not isinstance(row[flag], bool):
                errors.append(f'personnel row {index_row}: {flag} deve ser booleano')
        if not all(str(row.get(key, '')).strip() for key in ('rank','name','org')):
            errors.append(f'personnel row {index_row}: campos obrigatórios vazios')
    names = {str(row['name']) for row in personnel}
    if len({name.casefold() for name in names}) != len(personnel):
        errors.append('nomes duplicados no efetivo')
    public_data = data_path.read_text(encoding='utf-8')
    if '"number":' in public_data:
        errors.append('Nº BM detectado na camada pública')

    if contacts_meta.get('display') != 'public':
        errors.append('diretório WhatsApp não está marcado como visível')
    missing_contacts = sorted(names - set(contacts))
    extra_contacts = sorted(set(contacts) - names)
    if missing_contacts:
        errors.append(f'WhatsApp ausente para {len(missing_contacts)} militar(es): {missing_contacts[:5]}')
    if extra_contacts:
        errors.append(f'contatos sem militar ativo correspondente: {extra_contacts[:5]}')
    invalid_contacts = sorted(name for name, raw in contacts.items() if not normalize_phone(raw))
    if invalid_contacts:
        errors.append(f'WhatsApp inválido para {len(invalid_contacts)} militar(es): {invalid_contacts[:5]}')
    if len(contacts) != len(personnel):
        errors.append(f'cobertura WhatsApp={len(contacts)}/{len(personnel)}, esperado 100%')
    contacts_text = contacts_path.read_text(encoding='utf-8')
    if 'DAI2_BIRTHDAYS' in contacts_text or '@' in contacts_text:
        errors.append('arquivo de contatos contém dado não solicitado (aniversário/e-mail)')

    for forbidden_path in FORBIDDEN_PUBLIC_FILES:
        if forbidden_path.exists():
            errors.append(f'arquivo não autorizado presente: {forbidden_path.relative_to(ROOT)}')
    if tpb_rows:
        errors.append(f'TPB nominal publicado: {len(tpb_rows)} registro(s); esperado 0')
    frontend = '\n'.join((index, app, contacts_text, tpb_path.read_text(encoding='utf-8')))
    for phrase in BANNED_FRONTEND:
        if phrase in frontend:
            errors.append(f'dado/ação indevida no frontend: {phrase}')

    planned = sum(sum(int(grades.get(rank,0) or 0) for rank in RANKS) for grades in ddqod.values())
    by_org = Counter(row['org'] for row in personnel)
    claro = 0
    excess = 0
    filled = 0
    for org, grades in ddqod.items():
        existing = Counter(classify(row['rank']) for row in personnel if row['org'] == org)
        for rank in RANKS:
            planned_rank = int(grades.get(rank,0) or 0)
            existing_rank = int(existing.get(rank,0) or 0)
            claro += max(planned_rank - existing_rank, 0)
            filled += min(planned_rank, existing_rank)
            if org != 'SEMAD':
                excess += max(existing_rank - planned_rank, 0)
    if planned != int(meta.get('ddqodPlanned', -1)): errors.append(f'DDQOD previsto={planned}, metadado={meta.get("ddqodPlanned")}')
    if len(ddqod) != 17: errors.append(f'órgãos no recorte={len(ddqod)}, esperado 17')
    if len(personnel) != EXPECTED_ACTIVE: errors.append(f'efetivo no recorte={len(personnel)}, esperado {EXPECTED_ACTIVE}')
    if claro != EXPECTED_CLEAR: errors.append(f'claro no recorte={claro}, esperado {EXPECTED_CLEAR}')
    recalled = sum(row.get('reconvocado') is True for row in personnel)
    if recalled != EXPECTED_RECALLED:
        errors.append(f'reconvocados={recalled}, esperado {EXPECTED_RECALLED}')
    errors.extend(validate_chiefs(ddqod, personnel))
    chiefs = [row for row in personnel if row.get('chefe') is True]
    recalled_chiefs = sum(row.get('reconvocado') is True for row in chiefs)
    if len(chiefs) != EXPECTED_CHIEFS or recalled_chiefs != EXPECTED_RECALLED_CHIEFS:
        errors.append('total de chefias ou de chefias reconvocadas divergente')
    if not any(row['org'] == 'TJMG' and row['name'] == 'Carlos Eduardo de Oliveira' for row in chiefs):
        errors.append('chefia confirmada do TJMG divergente')
    ctpm = [row for row in personnel if row['org'] == 'CTPM']
    if len(ctpm) != EXPECTED_CTPM or sum(row.get('subunit') == 'Vespasiano' for row in ctpm) != 1:
        errors.append('efetivo do CTPM ou de Vespasiano divergente')
    if sum(int(ddqod.get('CTPM',{}).get(rank,0) or 0) for rank in RANKS) != 16:
        errors.append('CTPM deve ter 16 vagas previstas')
    if not personnel: errors.append('base de efetivo vazia')
    if sum(by_org.values()) != len(personnel): errors.append('efetivo não reconciliado por órgão')
    if by_org.get('SEMAD',0) != 1: errors.append('SEMAD deve ter 1 extra-DDQOD')
    if sum(int(ddqod.get('SEMAD',{}).get(rank,0) or 0) for rank in RANKS) != 0:
        errors.append('SEMAD não pode ter vaga prevista no DDQOD consultado')
    if filled + claro != planned: errors.append('DDQOD não reconciliado: preenchidas + claro ≠ previsto')
    if filled + excess + by_org['SEMAD'] != len(personnel):
        errors.append('efetivo não reconciliado com vagas preenchidas, excedentes e extra-DDQOD')
    if claro < 0 or excess < 0: errors.append('indicadores negativos impossíveis')

    if tpb_meta.get('current',{}).get('asOf') != '14/10/2026' or tpb_meta.get('current',{}).get('sourceSei') != '151390924':
        errors.append('TPB: fonte institucional de 14/10/2026 ausente')
    if tpb_meta.get('current',{}).get('pendingDeclared') != EXPECTED_TPB_STATUS['pendingDeclared']:
        errors.append('TPB: zero pendências declaradas não confirmado na base')
    if 'expected' in tpb_meta or 'historicCutoff' not in tpb_meta:
        errors.append('TPB: dados históricos expostos como atuais ou rastreio de arquivo ausente')
    if 'tpb-gauge' in app or 'tpb-kpis' in app or '69 concluídos' in app:
        errors.append('TPB: indicadores históricos ainda desenhados no modal')
    observed_tpb = {'asOf': tpb_meta.get('current',{}).get('asOf'), 'pendingDeclared': tpb_meta.get('current',{}).get('pendingDeclared')}

    required_layout = [
        'id="splash"','id="onboarding"','class="banner"','class="container"',
        'class="general-data"','class="color-legend"','class="row"','class="block"',
        'id="militaryList"','id="modal"','id="normasModal"','id="tpbModal"'
    ]
    for token in required_layout:
        if token not in index: errors.append(f'layout original ausente: {token}')
    if index.count('class="block"') != 17:
        errors.append(f'layout original: {index.count("class=\"block\"")} blocos, esperado 17')
    if 'mobile-nav' in index or 'section-card' in index or 'org-grid' in index:
        errors.append('redesign estrutural detectado; layout original deve ser preservado')
    if re.search(r'<div class="numbers">\s*Previsto:', index):
        errors.append('dados de efetivo duplicados/hardcoded no HTML dos blocos')
    if re.search(r'Total (?:Previsto|Existente|Claro):\s*\d+', index):
        errors.append('totais canônicos duplicados/hardcoded no HTML')

    required_refs = [
        DATA_REF,
        CONTACTS_REF,
        'data/tpb.js?v=2026.10.23.2',
        APP_REF,
        CSS_REF
    ]
    if any(ref not in index for ref in required_refs):
        errors.append('versionamento/referências do frontend incompletos')
    forbidden_refs = ['data/emails.js','assets/js/email-actions.js']
    if any(ref in index for ref in forbidden_refs):
        errors.append('referência indevida ainda presente no index')
    if 'runtime-updates.js' in index: errors.append('runtime-updates ainda carregado')
    if 'chart.js' in index.lower() or 'chart.js' in app.lower(): errors.append('Chart.js ainda é dependência')
    if 'Nr BM' in index: errors.append('UI ainda oferece Nº BM')
    if '.innerHTML' in app: errors.append('innerHTML detectado')
    if 'const safeStorage' not in app or 'dai2_onboarding_seen_v3' not in app:
        errors.append('persistência resiliente do onboarding v3 ausente')
    if "const splashDelay=localTest?2000:3000" not in app or 'setTimeout(showMain,splashDelay)' not in app:
        errors.append('splash obrigatória de 3 s pública / 2 s local, inclusive no retorno')
    if 'prefers-reduced-motion' not in css: errors.append('prefers-reduced-motion ausente')
    if 'viewport-fit=cover' not in index: errors.append('viewport-fit=cover ausente')
    if 'class="skip-link"' not in index: errors.append('skip-link ausente')
    if 'role="dialog"' not in index or 'close-button' not in index: errors.append('modal acessível incompleto')
    if 'aria-haspopup="dialog"' not in index: errors.append('gatilhos de modal sem aria-haspopup')
    if 'aria-expanded="false"' not in index: errors.append('controles expansíveis sem aria-expanded inicial')
    if 'function trapFocus' not in app: errors.append('focus trap dos modais ausente')
    if "setAttribute('inert'" not in app: errors.append('isolamento do conteúdo de fundo dos modais ausente')
    if 'Proteção de dados' in index or 'birthdayPanel' in index or 'Privacidade da camada pública' in index:
        errors.append('bloco visual de privacidade deveria estar removido')
    if 'Claro calculado por posto/graduação' in app:
        errors.append('texto explicativo de claro deveria estar removido')
    if 'normalizeWhatsApp' not in app or 'https://wa.me/${phone}?text=' not in app or 'whatsapp-number' not in app:
        errors.append('WhatsApp direto/visível por militar incompleto')
    footer = index.split('<footer>',1)[-1].split('</footer>',1)[0]
    if 'image-credit' in footer or 'Wikimedia Commons' in footer or 'CC BY 3.0' in footer:
        errors.append('crédito da imagem ainda aparece no rodapé')
    if 'class="hero-attribution"' not in index or 'Leo Drumond' not in index or 'creativecommons.org/licenses/by/3.0/' not in index:
        errors.append('atribuição da imagem indisponível no hero')

    # A interface, a base e as lotações devem compartilhar o mesmo escopo.
    block_orgs = re.findall(r'<div class="block" data-orgao="([^"]+)"', index)
    if set(block_orgs) != set(ddqod):
        errors.append('blocos de órgãos e DDQOD não coincidem')
    if set(by_org) - set(ddqod):
        errors.append('efetivo vinculado a órgão fora do escopo')
    if 'decisionPanel' in index or 'decision-' in index or 'assets/js/insights.js' in index or 'assets/css/insights.css' in index:
        errors.append('módulo gerencial excluído ainda referenciado')
    if (ROOT/'assets'/'js'/'insights.js').exists() or (ROOT/'assets'/'css'/'insights.css').exists():
        errors.append('arquivos do módulo gerencial excluído ainda presentes')
    if 'window.DAI2_RUNTIME' in app:
        errors.append('exportação do módulo gerencial excluído ainda presente')
    if "const chartMap=Object.fromEntries($$('.block[data-orgao]')" not in app:
        errors.append('registro dos blocos não utiliza seletor múltiplo')
    if meta.get('version') != '2.7.0' or meta.get('scopeCutoff') != '18/11/2026':
        errors.append('versão ou data da revisão de escopo incorretas')

    if 'Situação do TPB 2026' not in index or 'tpb-overview' not in app:
        errors.append('TPB intuitivo incompleto')

    hero_id = 'photo-1778876087506-47da0c3e6d98'
    if hero_id not in css:
        errors.append('hero corporativo governado ausente')
    required_hero_meta = ['photographer','source_page','image_url','license','retrieved']
    if any(not hero_meta.get(key) for key in required_hero_meta):
        errors.append('proveniência/licença do hero incompleta')
    if hero_id not in str(hero_meta.get('image_url','')):
        errors.append('hero-source não corresponde ao CSS atual')

    payload = {
        'ok': not errors,
        'version': meta.get('version'),
        'interface': '2.7.0',
        'layout': 'original-preserved-refined',
        'public_whatsapp': 'visible-direct',
        'contacts': len(contacts),
        'contact_coverage': f'{len(contacts)}/{len(personnel)}',
        'hero_governance': 'documented-and-runtime-tested',
        'ddqod_planned': planned,
        'personnel': len(personnel),
        'reconvocados': recalled,
        'chefias': len(chiefs),
        'chefias_reconvocadas': recalled_chiefs,
        'ctpm': len(ctpm),
        'filled_pg': filled,
        'claro_pg': claro,
        'excess_pg_ddqod': excess,
        'semad_extra_ddqod': by_org.get('SEMAD',0),
        'tpb_aggregate': observed_tpb,
        'errors': errors,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


if __name__ == '__main__':
    sys.exit(main())
