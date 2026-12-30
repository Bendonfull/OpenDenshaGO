'use strict';
(() => {
    const cancel = $('cancelTimetable');
    const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
    const shouldDefer = (path, data) => data && ['load', 'continue', 'schedule'].includes(path) &&
        ((data.route || route)?.segments || []).reduce((total, segment) => total + Number(segment.length), 0) > 20000;

    async function run(action, data) {
        const session = state?.session_id;
        const revision = serviceRevision;
        const post = (path, body) => api(path, body, {quiet: true});
        const initial = await post('timetable-start', {
            ...data, action, continuation: data.action, session_id: session,
        });
        const token = initial.token;
        let cancelled = false;
        let taken = false;
        cancel.hidden = false;
        cancel.disabled = false;
        cancel.onclick = () => {
            cancelled = true;
            cancel.disabled = true;
            void post('timetable-cancel', {token}).catch(() => {});
        };
        try {
            let status = initial;
            while (status.state === 'queued' || status.state === 'running') {
                RailLoading.live({...status, stage: cancelled ? '正在取消演算…' : status.stage});
                if (cancelled) throw Error('已取消演算');
                await delay(140);
                status = await api('timetable-status/' + token, undefined, {quiet: true});
            }
            if (cancelled || status.state === 'cancelled') throw Error('已取消演算');
            if (status.state !== 'ready') throw Error(status.error || '無法完成時刻演算');
            if (revision !== serviceRevision && action !== 'schedule') throw Error('班次已變更，已捨棄過期結果');
            cancel.disabled = true;
            RailLoading.live(status);
            const result = await post('timetable-take', {token});
            taken = true;
            return result;
        } finally {
            cancel.hidden = true;
            cancel.onclick = null;
            if (!taken && !cancelled) void post('timetable-cancel', {token}).catch(() => {});
        }
    }
    window.RailTimetable = {shouldDefer, run};
})();
