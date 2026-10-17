"use client";
import { useEffect, useState } from "react";
import { AudioLines, BookOpenText, Check, Clock3, Download, Headphones, LoaderCircle, MicVocal, Music2, PauseCircle, Play, Settings2, SlidersHorizontal, Sparkles, Volume2, WandSparkles } from "lucide-react";
import { API, AudioAsset, Voice, JobResult, StyleResult, callApi } from "../lib/api";

const INITIAL_TEXT = "في قلب السودان، تبدأ حكاية الذهب الأبيض. تمتد حقول السمسم تحت أشعة الشمس، ويحمل المزارعون أحلامهم إلى موسم حصاد جديد.\n\nهنا تلتقي الأرض بالأمل، وتبدأ رحلة من الحقل إلى العالم.";

type AppMode = "idle" | "working" | "ready" | "error";

export default function Studio() {
  const [original, setOriginal] = useState(INITIAL_TEXT);
  const [edited, setEdited] = useState(INITIAL_TEXT);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [assets, setAssets] = useState<AudioAsset[]>([]);
  const [voice, setVoice] = useState("espeak:ar");
  const [speed, setSpeed] = useState(1);
  const [sentencePause, setSentencePause] = useState(380);
  const [commaPause, setCommaPause] = useState(180);
  const [paragraphPause, setParagraphPause] = useState(850);
  const [musicId, setMusicId] = useState("none");
  const [effectId, setEffectId] = useState("none");
  const [musicGain, setMusicGain] = useState(0.18);
  const [effectGain, setEffectGain] = useState(0.1);
  const [effectOffset, setEffectOffset] = useState(0);
  const [glossaryText, setGlossaryText] = useState("");
  const [style, setStyle] = useState<StyleResult | null>(null);
  const [notice, setNotice] = useState("");
  const [job, setJob] = useState<JobResult | null>(null);
  const [mode, setMode] = useState<AppMode>("idle");
  const [busyAction, setBusyAction] = useState("");
  const [health, setHealth] = useState("");

  useEffect(() => {
    async function init() {
      try {
        const [v, a, h] = await Promise.all([
          callApi<{voices: Voice[]}>("/api/voices"),
          callApi<{assets: AudioAsset[]}>("/api/assets"),
          callApi<{status: string; espeak_ng: boolean}>("/api/health"),
        ]);
        setVoices(v.voices);
        setAssets(a.assets);
        setHealth(h.espeak_ng ? "محرك الصوت المحلي متاح" : "لا يوجد محرك محلي؛ تحقق من الخادم");
        if (v.voices.length) setVoice(v.voices[0].id);
      } catch (error) {
        setNotice(`تعذر الاتصال بالخادم: ${error instanceof Error ? error.message : "خطأ"}`);
        setHealth("الخادم غير متصل");
      }
    }
    void init();
  }, []);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") return;
    let cancelled = false;
    const poll = async () => {
      try {
        const next = await callApi<JobResult>(`/api/jobs/${job.job_id}`);
        if (cancelled) return;
        setJob(next);
        if (next.status === "completed") { setMode("ready"); setNotice(`تم توليد ${next.segments ?? 0} مقاطع صوتية، المدة ${next.duration_seconds ?? 0} ثانية.`); }
        if (next.status === "failed") { setMode("error"); setNotice(next.error || "فشل التوليد"); }
      } catch (e) {
        if (!cancelled) { setMode("error"); setNotice(e instanceof Error ? e.message : "خطأ"); }
      }
    };
    const handle = window.setInterval(() => void poll(), 1200);
    void poll();
    return () => { cancelled = true; window.clearInterval(handle); };
  }, [job?.job_id, job?.status]);

  function parseGlossary(): Record<string, string> | undefined {
    const pairs = glossaryText.split("\n").map(line => line.split("=").map(part => part.trim())).filter(p => p.length === 2 && p[0] && p[1]);
    return pairs.length ? Object.fromEntries(pairs) : undefined;
  }

  async function onDiacritize() {
    setBusyAction("diacritize");
    try {
      const result = await callApi<{text: string; mode: string; warning: string}>("/api/diacritize", { text: original, glossary: parseGlossary() });
      setEdited(result.text);
      setNotice(result.warning);
    } catch (e) { setNotice(e instanceof Error ? e.message : "تعذر التشكيل"); }
    finally { setBusyAction(""); }
  }

  async function onAnalyze() {
    setBusyAction("analyze");
    try {
      const result = await callApi<StyleResult>("/api/style", {text: edited});
      setStyle(result);
      setMusicId(result.music_id);
      setNotice(result.explanation);
    } catch (e) { setNotice(e instanceof Error ? e.message : "فشل التحليل"); }
    finally { setBusyAction(""); }
  }

  async function onGenerate() {
    setBusyAction("generate"); setMode("working"); setNotice(""); setJob(null);
    try {
      const result = await callApi<JobResult>("/api/generate", {
        text: edited, voice, speed,
        comma_pause_ms: commaPause, sentence_pause_ms: sentencePause, paragraph_pause_ms: paragraphPause,
        music_id: musicId, effect_id: effectId,
        music_gain: musicGain, effect_gain: effectGain,
        effect_offset_ms: Math.round(effectOffset * 1000), glossary: parseGlossary(),
      });
      setJob(result);
      setNotice("بدأ الخادم توليد التسجيل الحقيقي وتجهيز الموسيقى والمؤثرات.");
    } catch (e) { setMode("error"); setNotice(e instanceof Error ? e.message : "تعذر التوليد"); }
    finally { setBusyAction(""); }
  }

  const done = mode === "ready" && job?.job_id;
  const disabled = mode === "working" || busyAction !== "";
  const music = assets.filter(a => a.kind === "music");
  const effects = assets.filter(a => a.kind === "effect");

  return <div className="app-shell">
    <aside className="rail">
      <div className="brand-mark"><AudioLines size={23}/></div>
      <div className="rail-icon rail-selected" title="الاستوديو"><MicVocal size={21}/></div>
      <div className="rail-icon" title="المكتبة"><Music2 size={21}/></div>
      <div className="rail-icon" title="الإعدادات"><Settings2 size={21}/></div>
      <div className="rail-spacer"/><span className="rail-caption">MVP</span>
    </aside>
    <div className="app-main">
      <header className="topbar">
        <div><div className="topline">ARABIC AI VOICE STUDIO <span className="separator">/</span> مساحة العمل</div><h1>استوديو الصوت العربي <span>الذكي</span></h1></div>
        <div className="server-tag"><span className="server-dot"/>{health || "جاري فحص الخادم"}</div>
      </header>
      <main className="workspace">
        <section className="hero">
          <div className="eyebrow"><Sparkles size={14}/> إنتاج صوتي باللغة العربية</div>
          <h2>من الكلمات إلى تجربة صوتية متكاملة.</h2>
          <p>حرّر النص، اضبط التشكيل والوقفات، واختر صوتًا وموسيقى ومؤثرات. ثم أنشئ ملفك بصيغتي WAV وMP3.</p>
          <div className="hero-chips"><span>RTL أصيل</span><span>تشكيل قابل للتصحيح</span><span>مزج صوتي فعلي</span></div>
        </section>
        <div className="columns">
          <div className="editor-column">
            <section className="panel">
              <div className="panel-header"><div><div className="section-index">01 / النص</div><h3><BookOpenText size={19}/> محرر النص العربي</h3></div><span className="mini-stat">{original.length} حرف</span></div>
              <label htmlFor="original" className="field-label">النص الأصلي</label>
              <textarea id="original" className="text-editor" value={original} maxLength={6000} onChange={e=>{const value=e.target.value;setEdited(prev=>prev===original?value:prev);setOriginal(value);setMode("idle");setJob(null)}} placeholder="ضع النص العربي هنا..." />
              <div className="action-row"><button type="button" className="btn btn-secondary" disabled={disabled || !original.trim()} onClick={()=>void onDiacritize()}><WandSparkles size={16}/>{busyAction==="diacritize"?"جاري التشكيل":"اقتراح التشكيل"}</button><button type="button" className="btn btn-outline" disabled={disabled || !edited.trim()} onClick={()=>void onAnalyze()}><Sparkles size={16}/>{busyAction==="analyze"?"جاري التحليل":"اقتراح الإلقاء"}</button></div>
              <div className="divider-line"/>
              <div className="field-heading"><label htmlFor="edited" className="field-label">النص النهائي الذي سيُقرأ</label><span>قابل للتعديل يدويًا</span></div>
              <textarea id="edited" className="text-editor vocalized" value={edited} maxLength={6000} onChange={e=>{setEdited(e.target.value); setMode("idle"); setJob(null)}} placeholder="راجع التشكيل هنا قبل التوليد" />
              <label htmlFor="glossary" className="field-label">قاموس النطق المخصص (سطر لكل كلمة: كلمة=النطق المشكول)</label><textarea id="glossary" className="text-editor" rows={3} value={glossaryText} onChange={e=>setGlossaryText(e.target.value)} placeholder="سمسم=سِمْسِم" />
              <div className="help"><Check size={15}/> علامات التشكيل المكتوبة يدويًا تبقى محفوظة أثناء التشكيل المحدود. الأرقام تُحوَّل إلى كلمات عند اقتراح التشكيل وعند التوليد. تعديل النص الأصلي لا يمسح النص النهائي بعد أن تعدّله أو تشكّله. افصل الفقرات بسطر فارغ.</div>
            </section>
            <section className="panel">
              <div className="panel-header"><div><div className="section-index">02 / خيارات الصوت</div><h3><SlidersHorizontal size={19}/> ضبط الصوت والوقفات</h3></div></div>
              <div className="two-fields">
                <div className="field"><label htmlFor="voice">الصوت</label><select id="voice" value={voice} onChange={e=>setVoice(e.target.value)}>{voices.length ? voices.map(v=><option key={v.id} value={v.id}>{v.label}</option>) : <option value="">لا تتوفر أصوات</option>}</select></div>
                <div className="field"><label htmlFor="speed">سرعة الإلقاء <strong>{speed.toFixed(2)}×</strong></label><input id="speed" type="range" min="0.7" max="1.4" step="0.05" value={speed} onChange={e=>setSpeed(Number(e.target.value))}/></div>
                <div className="field"><label htmlFor="commaPause">وقفات الفواصل <strong>{commaPause} ms</strong></label><input id="commaPause" type="range" min="0" max="1200" step="25" value={commaPause} onChange={e=>setCommaPause(Number(e.target.value))}/></div>
                <div className="field"><label htmlFor="sentencePause">وقفات الجمل <strong>{sentencePause} ms</strong></label><input id="sentencePause" type="range" min="0" max="2000" step="50" value={sentencePause} onChange={e=>setSentencePause(Number(e.target.value))}/></div>
                <div className="field"><label htmlFor="paragraphPause">وقفات الفقرات <strong>{paragraphPause} ms</strong></label><input id="paragraphPause" type="range" min="0" max="4000" step="50" value={paragraphPause} onChange={e=>setParagraphPause(Number(e.target.value))}/></div>
              </div>
              {style && <div className="style-result"><Sparkles size={17}/><div><b>{style.name}</b><small>اقتراح أسلوبي فقط — المحرك المحلي لا ينفّذ المشاعر فعليًا.</small></div></div>}
            </section>
          </div>
          <div className="controls-column">
            <section className="panel">
              <div className="panel-header"><div><div className="section-index">03 / التصميم الصوتي</div><h3><Music2 size={19}/> الموسيقى والمؤثرات</h3></div></div>
              <div className="field"><label htmlFor="music">الخلفية الموسيقية</label><select id="music" value={musicId} onChange={e=>setMusicId(e.target.value)}><option value="none">بدون موسيقى</option>{music.map(a=><option key={a.id} value={a.id}>{a.label}</option>)}</select></div>
              {musicId!=="none" && <><div className="field slider-box"><label htmlFor="musicGain">مستوى الموسيقى <strong>{Math.round(musicGain*100)}%</strong></label><input id="musicGain" type="range" min="0" max="0.6" step="0.02" value={musicGain} onChange={e=>setMusicGain(Number(e.target.value))}/></div><audio className="asset-player" controls src={`${API}/api/assets/${musicId}/preview`}/></>}
              <div className="divider-line"/>
              <div className="field"><label htmlFor="effect">الأجواء والمؤثرات</label><select id="effect" value={effectId} onChange={e=>setEffectId(e.target.value)}><option value="none">بدون مؤثرات</option>{effects.map(a=><option key={a.id} value={a.id}>{a.label}</option>)}</select></div>
              {effectId!=="none" && <><div className="field slider-box"><label htmlFor="effectGain">مستوى المؤثر <strong>{Math.round(effectGain*100)}%</strong></label><input id="effectGain" type="range" min="0" max="0.4" step="0.02" value={effectGain} onChange={e=>setEffectGain(Number(e.target.value))}/></div><div className="field slider-box"><label htmlFor="effectOffset">بداية دخول المؤثر <strong>{effectOffset.toFixed(1)} ث</strong></label><input id="effectOffset" type="range" min="0" max="120" step="0.5" value={effectOffset} onChange={e=>setEffectOffset(Number(e.target.value))}/></div><audio className="asset-player" controls src={`${API}/api/assets/${effectId}/preview`}/></>}
              <p className="licence-caption">الملفات الصوتية المضمّنة مولّدة برمجيًا لهذا المشروع. المؤثر يبدأ عند الثانية المحددة ويتكرر حتى نهاية المقطع.</p>
            </section>
            <section className="panel production-panel">
              <div className="panel-header"><div><div className="section-index">04 / الإنتاج</div><h3><Headphones size={19}/> معاينة وتصدير</h3></div></div>
              <div className="timeline-fake"><div className="ruler"><Clock3 size={14}/> تصور للمسارات (ليس محررًا تفاعليًا)</div><div className="track"><span><MicVocal size={15}/> الصوت</span><div className="wave"><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/></div></div><div className="track"><span><Music2 size={15}/> الموسيقى</span><div className="wave slim"><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/><i/></div></div></div>
              <button className="btn btn-primary render-button" type="button" onClick={()=>void onGenerate()} disabled={disabled || !edited.trim() || !voices.length}>{mode==="working" || busyAction==="generate" ? <LoaderCircle size={19} className="spin"/>:<Play size={19}/>} {mode==="working"?"جاري إنشاء التسجيل...":"إنشاء الصوت النهائي"}</button>
              {notice && <div role="status" className={`notice ${mode==="error"?"notice-error":""}`}>{notice}</div>}
              {done && <div className="result"><div className="success-label"><Check size={16}/> التسجيل جاهز — {job?.duration_seconds} ثانية</div><audio controls className="output-player" src={`${API}/api/jobs/${job.job_id}/preview`}/><div className="download-actions"><a className="btn btn-secondary" href={`${API}/api/download/${job.job_id}/mp3`}><Download size={16}/> MP3</a><a className="btn btn-outline" href={`${API}/api/download/${job.job_id}/wav`}><Download size={16}/> WAV</a></div></div>}
              <div className="warning-small"><Volume2 size={15}/> eSpeak NG صوت تجريبي محلي آلي؛ جودة الأصوات الطبيعية تتطلب تهيئة موصل SILMA أو موفر آخر.</div>
            </section>
          </div>
        </div>
        <footer>Arabic AI Voice Studio — نسخة تطويرية محلية • لا تفتح هذا الخادم للعامة دون مصادقة وضوابط استخدام.</footer>
      </main>
    </div>
  </div>;
}
