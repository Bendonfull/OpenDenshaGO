'use strict';
(() => {
    const nav = $('workshopTabs');
    const frame = $('workshopPanels');
    const status = $('workshopSaveStatus');
    const tabs = [...nav.querySelectorAll('[role="tab"]')];
    const prefix = 'workshop-tab-';
    const scrollPositions = new Map();
    let selected = tabs[0];
    let database;
    let saveRevision = 0;

    function openDatabase() {
        database ??= new Promise((resolve, reject) => {
            if (!window.indexedDB) {
                reject(Error('瀏覽器不支援本機草稿'));
                return;
            }
            const request = indexedDB.open('opendenshago-workshop', 1);
            request.onupgradeneeded = () => request.result.createObjectStore('drafts');
            request.onsuccess = () => {
                const db = request.result;
                db.onversionchange = () => {
                    db.close();
                    database = null;
                };
                resolve(db);
            };
            request.onerror = () => reject(request.error);
            request.onblocked = () => reject(Error('本機草稿正在其他分頁使用'));
        }).catch(error => {
            database = null;
            throw error;
        });
        return database;
    }

    function flushInputs() {
        const active = document.activeElement;
        if (frame.contains(active) && active.matches('input, select, textarea')) active.blur();
        return window.flushAnnouncementEdits?.() !== false;
    }

    async function saveDraft() {
        if (!draft) return;
        const revision = ++saveRevision;
        status.textContent = '儲存草稿中…';
        try {
            const saved = {route: clone(draft), section: selected.id.slice(prefix.length)};
            const db = await openDatabase();
            await new Promise((resolve, reject) => {
                const transaction = db.transaction('drafts', 'readwrite');
                transaction.oncomplete = resolve;
                transaction.onabort = () => reject(transaction.error);
                transaction.objectStore('drafts').put(saved, 'current');
            });
            if (revision === saveRevision) status.textContent = '本機草稿已自動儲存';
        } catch {
            if (revision === saveRevision) status.textContent = '無法儲存到瀏覽器。可下載 JSON 保存目前草稿。';
        }
    }

    function show(next, focus = false) {
        const selectedPanel = $(selected.getAttribute('aria-controls'));
        scrollPositions.set(selected.id, frame.scrollTop);
        selectedPanel.hidden = true;
        selected.setAttribute('aria-selected', 'false');
        selected.tabIndex = -1;
        selected = next;
        selected.setAttribute('aria-selected', 'true');
        selected.tabIndex = 0;
        $(selected.getAttribute('aria-controls')).hidden = false;
        frame.scrollTop = scrollPositions.get(selected.id) || 0;
        if (focus) selected.focus();
        selected.scrollIntoView?.({block: 'nearest', inline: 'nearest', behavior: 'instant'});
        if (selected.id === prefix + 'segments') drawElevation();
        if (selected.id === prefix + 'missions') window.refreshMissionEditor?.();
    }

    function openSection(name, focus = false) {
        const next = $(prefix + name);
        if (!next || !flushInputs()) {
            if (next) status.textContent = '請修正未儲存的輸入後再切換分頁。';
            return false;
        }
        if (next !== selected) {
            show(next, focus);
            void saveDraft();
        }
        return true;
    }

    nav.addEventListener('click', event => {
        const next = event.target.closest('[role="tab"]');
        if (next) openSection(next.id.slice(prefix.length));
    });
    nav.addEventListener('keydown', event => {
        const index = tabs.indexOf(event.target);
        if (index < 0) return;
        const destinations = {
            ArrowLeft: (index - 1 + tabs.length) % tabs.length,
            ArrowRight: (index + 1) % tabs.length,
            Home: 0, End: tabs.length - 1,
        };
        if (!(event.key in destinations)) return;
        event.preventDefault();
        openSection(tabs[destinations[event.key]].id.slice(prefix.length), true);
    });
    $('editor').addEventListener('click', event => {
        const button = event.target.closest('[data-open-workshop]');
        if (button && openSection(button.dataset.openWorkshop)) {
            $(button.dataset.workshopFocus)?.focus();
        }
    });

    window.openWorkshopSection = openSection;
    window.saveWorkshopDraft = saveDraft;
    window.leaveWorkshop = () => {
        if (!flushInputs()) {
            status.textContent = '請修正未儲存的輸入後再離開工坊。';
            return false;
        }
        void saveDraft();
        return true;
    };
    window.restoreWorkshopDraft = async () => {
        const previous = draft;
        try {
            const db = await openDatabase();
            const saved = await new Promise((resolve, reject) => {
                const request = db.transaction('drafts').objectStore('drafts').get('current');
                request.onsuccess = () => resolve(request.result);
                request.onerror = () => reject(request.error);
            });
            if (draft !== previous || saveRevision || !Array.isArray(saved?.route?.segments)
                || !Array.isArray(saved.route.stations)) return;
            RailObjects.ensure(saved.route);
            draft = saved.route;
            editorAccepted();
            const next = $(prefix + saved.section);
            if (next && next !== selected) show(next);
            if (currentTab === 'editor') fillEditor();
            status.textContent = '已還原本機草稿';
        } catch {
            // The workshop still accepts JSON files if browser storage is disabled.
        }
    };
})();
