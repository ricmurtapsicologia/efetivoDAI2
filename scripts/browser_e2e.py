#!/usr/bin/env python3
"""Browser gate for E2E + QA + Accessibility + UX + UI on the DAI/2 portal."""
from __future__ import annotations

import json
import os
import re
import sys
from playwright.sync_api import sync_playwright
from site_audit import (EXPECTED_ACTIVE, EXPECTED_CLEAR, EXPECTED_CTPM,
                        EXPECTED_CHIEFS, EXPECTED_RECALLED_CHIEFS)

BASE = os.environ.get('DAI2_BASE_URL', 'http://127.0.0.1:8000')
EMAIL_RE = re.compile(r'\b[^\s@]+@[^\s@]+\.[^\s@]+\b')


def check(results, name, condition, detail=''):
    ok = bool(condition)
    results.append({'test': name, 'ok': ok, 'detail': detail})
    print(f"{'PASS' if ok else 'FAIL'} | {name}" + (f" | {detail}" if detail else ''))
    return ok


def check_chiefs(page, results):
    """Confere as listas com a base publicada, sem abrir conversas nem registrar telefones."""
    field = page.locator('#searchInput')
    cards = page.locator('#searchResult .modal-military-item')
    roster = page.locator('#militares-list .modal-military-item')
    people = page.evaluate('window.DAI2_PERSONNEL')
    chiefs = {p['org']: p for p in people if p.get('chefe') is True}

    def search(query):
        field.fill(query)
        field.press('Enter')

    def snapshot(items):
        return items.evaluate_all("""items => items.map(card => {
          const line=card.firstElementChild;
          return [line.textContent, line.querySelectorAll('strong + .chefe-badge').length,
                  card.querySelectorAll('.reconvocado-badge').length,
                  card.querySelectorAll('.whatsapp-action:enabled').length];
        })""")

    def expected(p):
        chief = p.get('chefe') is True
        name = 'Nome: ' + ('CHEFE ' if chief else '') + p['rank'] + ' ' + p['name']
        return [name, int(chief), int(p.get('reconvocado') is True), 1]

    for query in ('chefe', 'CHEFES'):
        search(query)
        rows = snapshot(cards)
        check(results, f'Chefias · {query} em ordem de órgão',
              len(rows) == EXPECTED_CHIEFS and rows == [expected(chiefs[o]) for o in sorted(chiefs)]
              and sum(row[2] for row in rows) == EXPECTED_RECALLED_CHIEFS)
    check(results, 'Chefias · contraste e texto do marcador', cards.evaluate_all("""items =>
      items.length > 0 && items.every(card => {
        const badge=card.querySelector('.chefe-badge');
        return badge && badge.textContent==='CHEFE' && badge.offsetHeight > 0
          && getComputedStyle(badge).color==='rgb(255, 255, 255)'
          && getComputedStyle(badge).backgroundColor==='rgb(185, 28, 28)';
      })"""))

    mismatches = []
    for org in sorted(page.evaluate('Object.keys(window.DAI2_DDQOD)')):
        block = page.locator(f'.block[data-orgao="{org}"]')
        block.press('Enter')
        listed = snapshot(roster)
        members = [expected(p) for p in people if p['org'] == org]
        chief = [expected(chiefs[org])] if org in chiefs else []
        ok = (sorted(listed) == sorted(members) and listed[:len(chief)] == chief
              and page.locator('#modal .modal-content').evaluate('el => el.scrollTop === 0'))
        page.keyboard.press('Escape')
        search(org)
        ok = ok and snapshot(cards) == listed
        search('chefe ' + org)
        if not ok or snapshot(cards) != chief:
            mismatches.append(org)
    check(results, 'Chefias · 17 listas e consultas por órgão', not mismatches, ', '.join(mismatches))

    failures = 0
    for person in people:
        search(person['name'])
        if snapshot(cards) != [expected(person)]:
            failures += 1
    check(results, 'Chefias · consultas nominais, dois marcadores e botões de contato',
          len(people) == EXPECTED_ACTIVE and not failures, f'{len(people)-failures}/{len(people)}')
    search('Vespasiano')
    check(results, 'Chefias · filtro de subunidade não acrescenta a chefia do CTPM',
          cards.count() == 1 and cards.locator('.chefe-badge').count() == 0)
    for query in ('chefe TJM', 'Emerson Alexandre'):
        search(query)
        check(results, 'Chefias · consulta sem correspondência limpa o resultado',
              cards.count() == 0 and page.locator('#searchResult').inner_text() == 'Nenhum militar encontrado.')

    search('chefe')
    fits = """items => items.length > 0 && items.every(card =>
        card.scrollWidth <= card.clientWidth + 1 &&
        card.firstElementChild.scrollWidth <= card.firstElementChild.clientWidth + 1)"""
    for width, zoom in [(320, 1), (375, 1), (768, 1), (1024, 1), (1366, 1), (1366, 2)]:
        page.set_viewport_size({'width':width, 'height':900})
        page.evaluate('zoom => { document.documentElement.style.zoom = zoom }', zoom)
        page.locator('.block[data-orgao="CTPM"]').press('Enter')
        check(results, f'Chefias · cartões em {width}px com zoom de {zoom*100}%',
              roster.evaluate_all(fits) and cards.evaluate_all(fits)
              and roster.first.locator('.chefe-badge').is_visible()
              and roster.first.locator('.reconvocado-badge').is_visible())
        page.keyboard.press('Escape')
    page.evaluate("document.documentElement.style.removeProperty('zoom')")


def main() -> int:
    results = []
    console_errors = []
    page_errors = []
    failed_requests = []
    bad_responses = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width': 1366, 'height': 900}, locale='pt-BR')
        page = context.new_page()
        page.on('console', lambda msg: console_errors.append(msg.text) if msg.type == 'error' and not msg.text.startswith('Failed to load resource') else None)
        page.on('pageerror', lambda exc: page_errors.append(str(exc)))
        page.on('requestfailed', lambda req: failed_requests.append(req.url))
        page.on('response', lambda res: bad_responses.append((res.status, res.url)) if res.status >= 400 else None)

        response = page.goto(BASE, wait_until='networkidle')
        check(results, 'E2E 01 · página responde', response is not None and response.ok, str(response.status if response else 'sem resposta'))
        check(results, 'QA 01 · sem erro JavaScript de console inicial', not console_errors, '; '.join(console_errors[:3]))
        check(results, 'QA 02 · sem pageerror inicial', not page_errors, '; '.join(page_errors[:3]))

        page.locator('#onboarding').wait_for(state='visible', timeout=7000)
        check(results, 'UX 01 · onboarding aparece após splash de 2 s no ambiente local', page.locator('#onboarding').is_visible())
        check(results, 'Accessibility · fundo inerte durante onboarding', page.locator('#mainContent').evaluate("el => el.hasAttribute('inert')"))
        page.keyboard.press('Shift+Tab')
        check(results, 'Accessibility · foco preso no onboarding', page.locator('#onboarding').evaluate('el => el.contains(document.activeElement)'))
        for step in range(1, 5):
            active = page.locator('.onboarding-step:not(.hidden)')
            check(results, f'E2E 0{step+1} · onboarding etapa {step}', active.count() == 1 and active.is_visible())
            active.locator('.btn-continue').click()
        check(results, 'E2E 06 · conteúdo principal após onboarding', page.locator('#mainContent').is_visible())
        check(results, 'UI 01 · 17 blocos renderizados', page.locator('.block').count() == 17)

        hero_info = page.evaluate(r"""
          async () => {
            const bg = getComputedStyle(document.querySelector('header.banner')).backgroundImage;
            const m = bg.match(/url\(["']?(https?:[^"')]+)["']?\)/);
            if (!m) return {ok:false,url:'',width:0,height:0};
            return await new Promise(resolve => {
              const img = new Image();
              const timer = setTimeout(() => resolve({ok:false,url:m[1],width:0,height:0,timeout:true}), 8000);
              img.onload = () => { clearTimeout(timer); resolve({ok:img.naturalWidth >= 1600,url:m[1],width:img.naturalWidth,height:img.naturalHeight}); };
              img.onerror = () => { clearTimeout(timer); resolve({ok:false,url:m[1],width:0,height:0}); };
              img.src = m[1];
            });
          }
        """)
        check(results, 'UI 02 · hero corporativo realmente carrega em alta resolução', hero_info.get('ok'), json.dumps(hero_info, ensure_ascii=False))
        check(results, 'QA 03 · hero corresponde ao ativo governado', 'photo-1778876087506-47da0c3e6d98' in hero_info.get('url',''), hero_info.get('url',''))

        general = page.locator('.general-data').inner_text()
        totals = [int(value) for value in re.findall(r'\d+', general)]
        check(results, 'QA 04 · totais canônicos renderizados', totals == [97, EXPECTED_ACTIVE, EXPECTED_CLEAR], general.replace('\n',' | '))
        check(results, 'UX 02 · texto técnico de claro removido', 'Claro calculado por posto/graduação' not in general)
        check(results, 'UX 03 · bloco visual de privacidade removido', page.locator('#birthdayPanel').count() == 0 and 'Proteção de dados' not in page.locator('body').inner_text())
        ctpm_text = page.locator('.block[data-orgao="CTPM"]').inner_text()
        check(results, 'QA 05 · vagas e efetivo do CTPM', all(term in ctpm_text for term in ['Previsto: 16', f'Existente: {EXPECTED_CTPM}', 'Claro P/G: 2']), ctpm_text.replace('\n',' | '))
        page.locator('.block[data-orgao="CTPM"]').click()
        ctpm_cards = page.locator('#militares-list .modal-military-item')
        check(results, 'CTPM · relação e contatos ativos',
              ctpm_cards.count() == ctpm_cards.locator('.whatsapp-action:enabled').count() == EXPECTED_CTPM)
        check(results, 'CTPM · apenas um militar em Vespasiano',
              ctpm_cards.filter(has_text='Vespasiano').count() == 1)
        check(results, 'CTPM · indicação individual de reconvocado',
              ctpm_cards.locator('.reconvocado-badge').count() == 13)
        page.keyboard.press('Escape')
        page.locator('#searchInput').fill('Vespasiano')
        page.locator('#searchInput').press('Enter')
        unit = page.locator('#searchResult .modal-military-item')
        check(results, 'CTPM · consulta por subunidade',
              unit.count() == 1 and 'CTPM' in unit.inner_text() and unit.locator('.reconvocado-badge').count() == 1)

        first_block = page.locator('.block[data-orgao="AFAS"]')
        first_block.focus()
        page.keyboard.press('Enter')
        check(results, 'E2E 07 · bloco abre modal por teclado', page.locator('#modal').is_visible())
        check(results, 'Accessibility 01 · modal possui título contextual', 'AFAS' in page.locator('#modalTitle').inner_text())
        page.keyboard.press('Shift+Tab')
        active_tag = page.evaluate("document.activeElement && (document.activeElement.id || document.activeElement.className || document.activeElement.tagName)")
        check(results, 'Accessibility 02 · foco permanece no modal', page.locator('#modal').evaluate("m => m.contains(document.activeElement)"), str(active_tag))
        card_count = page.locator('#militares-list .modal-military-item').count()
        check(results, 'E2E 08 · cada militar do modal tem número visível', card_count > 0 and page.locator('#militares-list .whatsapp-number').count() == card_count)
        check(results, 'E2E 09 · cada militar do modal tem botão WhatsApp', page.locator('#militares-list .whatsapp-action').count() == card_count)
        page.keyboard.press('Escape')
        check(results, 'E2E 10 · Escape fecha modal', not page.locator('#modal').is_visible())
        check(results, 'Accessibility 03 · foco retorna ao bloco acionador', page.evaluate("document.activeElement?.dataset?.orgao === 'AFAS'"))

        page.locator('#searchInput').fill('Silvana Tiengo')
        page.locator('#searchButton').click()
        search_text = page.locator('#searchResult').inner_text()
        check(results, 'E2E 11 · pesquisa nominal funciona', 'Silvana Tiengo' in search_text and 'AFAS' in search_text, search_text.replace('\n',' | ')[:260])
        check(results, 'E2E 12 · número WhatsApp de Silvana está visível', '+55 (31) 99174-3862' in search_text, search_text.replace('\n',' | ')[:260])
        check(results, 'E2E 13 · pesquisa traz ação WhatsApp', page.locator('#searchResult .whatsapp-action').count() == 1)
        page.evaluate("window.__opened=[]; window.open=(url)=>{window.__opened.push(url); return null;}")
        page.locator('#searchResult .whatsapp-action').click()
        opened = [url for url in page.evaluate('window.__opened') if isinstance(url, str) and url]
        whatsapp_url = opened[-1] if opened else ''
        check(results, 'E2E 14 · WhatsApp abre diretamente o destinatário correto', whatsapp_url.startswith('https://wa.me/5531991743862?text='), str(opened))

        page.locator('#searchInput').fill('Diego Natalino dos Santos')
        page.locator('#searchButton').click()
        diego_text = page.locator('#searchResult').inner_text()
        check(results, 'QA 06 · número legado de Diego é normalizado para 9 dígitos', '+55 (31) 98849-7210' in diego_text, diego_text.replace('\n',' | ')[:260])

        page.locator('#rankSelect').select_option('Sgt/SubTen')
        page.locator('#rankButton').click()
        claro_text = page.locator('#claroResult').inner_text()
        check(results, 'E2E 15 · pesquisa de claro por P/G funciona', bool(claro_text.strip()) and 'Claro' in claro_text, claro_text.replace('\n',' | ')[:220])
        check(results, 'CTPM · dois claros de SubTen/Sgt na pesquisa',
              f'CTPM: Previsto = 16, Existente = {EXPECTED_CTPM}, Claro = 2' in claro_text)

        page.locator('#showListBtn').click()
        check(results, 'E2E 16 · lista DDQOD expande', page.locator('#militaryList').is_visible())
        check(results, 'QA 07 · SEMAD aparece como extra-DDQOD', '0 previsto no DDQOD' in page.locator('#militaryList').inner_text())

        check(results, 'Data 04 · órgãos alinhados ao DDQOD',
              page.locator('.block').count() == len(page.evaluate("Object.keys(window.DAI2_DDQOD)")) == 17)
        check(results, 'Data 05 · efetivo revisado',
              page.evaluate("window.DAI2_PERSONNEL.length") == EXPECTED_ACTIVE)
        check(results, 'UX 07 · painel gerencial removido',
              page.locator('#decisionPanel').count() == 0 and page.locator('[id^="decision"]').count() == 0)
        check(results, 'QA 12 · sem ativos gerenciais carregados',
              page.evaluate("![...document.scripts].some(s => s.src.includes('insights.js')) && ![...document.styleSheets].some(s => (s.href || '').includes('insights.css'))"))
        check(results, 'Data 06 · lista DDQOD atualizada', page.locator('#militaryList li').count() == 17)

        body_text = page.locator('body').inner_text()
        check(results, 'Data 01 · números WhatsApp são efetivamente visíveis', '+55 (' in body_text)
        check(results, 'Data 02 · nenhum e-mail visível', EMAIL_RE.search(body_text) is None)

        check(results, 'Performance · conteúdo jurídico sob demanda', page.locator('#normasContent').evaluate('el => el.childElementCount === 0'))
        page.locator('#normasToggleBtn').click()
        check(results, 'E2E 17 · modal jurídico abre', page.locator('#normasModal').is_visible())
        check(results, 'QA 08 · modal jurídico contém fonte/ressalva', 'fonte primária prevalecem' in page.locator('#normasContent').inner_text().lower())
        page.keyboard.press('Escape')

        page.locator('#tpbToggleBtn').click()
        tpb_text = page.locator('#tpbContent').inner_text()
        check(results, 'E2E 18 · TPB abre', page.locator('#tpbModal').is_visible())
        check(results, 'UX 04 · TPB apresenta situação corrente clara', all(term in tpb_text for term in ['0','Todos','14/10/2026','Ofício CBMMG/DAI-2 nº 569/2026']))
        check(results, 'QA 09 · nenhuma métrica histórica exposta como atual', page.locator('#tpbContent .tpb-current-stat').count() == 2 and not any(term in tpb_text for term in ['81,2%','69 de 85','7 militares exigem ação','Não concluídos no corte histórico']))
        check(results, 'QA 10 · origem SEI e ressalva evidenciadas', '151390924' in tpb_text and 'atos de convocação não substituem atas' in tpb_text.lower())

        check(results, 'Data 03 · TPB permanece sem lista nominal', page.locator('#tpbContent .tpb-item').count() == 0 and page.locator('#tpbContent input').count() == 0)
        page.keyboard.press('Escape')

        unlabeled_controls = page.evaluate("""
          () => [...document.querySelectorAll('input,select,textarea,button')]
            .filter(el => {
              if (el.offsetParent === null) return false;
              const txt = (el.innerText || el.value || '').trim();
              const aria = el.getAttribute('aria-label') || el.getAttribute('aria-labelledby');
              const id = el.id;
              const label = id ? document.querySelector(`label[for="${id}"]`) : null;
              return !txt && !aria && !label;
            }).map(el => el.id || el.outerHTML.slice(0,80))
        """)
        check(results, 'Accessibility 04 · controles visíveis possuem nome acessível', not unlabeled_controls, json.dumps(unlabeled_controls, ensure_ascii=False))

        small_targets = page.evaluate("""
          () => [...document.querySelectorAll('button')]
            .filter(el => el.offsetParent !== null && !el.disabled)
            .map(el => ({id:el.id || el.className, r:el.getBoundingClientRect()}))
            .filter(x => x.r.height < 44 || x.r.width < 44)
            .map(x => `${x.id}:${Math.round(x.r.width)}x${Math.round(x.r.height)}`)
        """)
        check(results, 'Accessibility 05 · alvos de toque ≥ 44 px', not small_targets, ', '.join(small_targets[:8]))

        page.set_viewport_size({'width': 375, 'height': 812})
        page.reload(wait_until='domcontentloaded')
        check(results, 'UX · splash preservada no retorno, com fundo inerte', not page.locator('#splash').evaluate("el => el.classList.contains('hidden')") and page.locator('#mainContent').evaluate("el => el.hasAttribute('inert')"))
        page.wait_for_function("document.querySelector('#splash').classList.contains('hidden')", timeout=7000)
        check(results, 'UX · duração local da splash no retorno ≥ 2 s desde início da navegação', page.evaluate("performance.now() >= 2000"))
        check(results, 'Accessibility · conteúdo liberado após splash', not page.locator('#mainContent').evaluate("el => el.hasAttribute('inert')"))
        page.wait_for_load_state('networkidle')
        page.locator('#mainContent').wait_for(state='visible', timeout=7000)
        check(results, 'UI 03 · mobile sem overflow horizontal', page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 4'), str(page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')))
        check(results, 'UI 04 · blocos mobile em coluna única', page.locator('.block').first.evaluate("el => el.getBoundingClientRect().width <= window.innerWidth - 20"))
        check(results, 'UX 05 · onboarding não reaparece após concluído', not page.locator('#onboarding').is_visible())
        check(results, 'UX 06 · conteúdo principal permanece acessível no mobile', page.locator('#mainContent').is_visible())

        title_size = page.locator('.title').evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
        body_size = page.locator('body').evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
        check(results, 'UI 05 · hierarquia tipográfica preservada', title_size >= 24 and body_size >= 14, f'title={title_size}px body={body_size}px')

        check_chiefs(page, results)
        check(results, 'QA 10 · sem erros JavaScript ao final', not console_errors and not page_errors, f'console={console_errors[:3]} page={page_errors[:3]}')
        local_failures = [url for url in failed_requests if url.startswith(BASE)]
        local_bad = [f'{status} {url}' for status,url in bad_responses if url.startswith(BASE)]
        check(results, 'QA 11 · assets locais sem falha de rede/HTTP', not local_failures and not local_bad, '; '.join((local_failures + local_bad)[:5]))

        browser.close()

    failed = [item for item in results if not item['ok']]
    print(json.dumps({'ok':not failed,'base':BASE,'passed':len(results)-len(failed),'total':len(results),'failed':failed}, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main())
