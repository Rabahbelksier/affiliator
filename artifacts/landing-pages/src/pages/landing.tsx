import { useEffect, useState } from "react";
import { Link, useParams } from "wouter";
import {
  useGetLandingPageData,
  getGetLandingPageDataQueryKey,
  useListLandingMarketers,
} from "@workspace/api-client-react";
import { Download, Send, Globe, ArrowUpRight, Users, Tag, Clock, RotateCw, ShieldCheck, Zap, X } from "lucide-react";
import { SiTelegram, SiFacebook, SiInstagram } from "react-icons/si";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

type Lang = "ar" | "en";

const T = {
  ar: {
    badge: "صفقات علي إكسبريس الحقيقية",
    by: "يقدّمها",
    download: "تحميل التطبيق",
    webApp: "رابط التطبيق (نسخة الويب)",
    bot: "بوت تيليجرام",
    offers: "عروض مختارة الآن",
    offersSub: "أسعار محدّثة بعد الكوبونات والتخفيضات",
    was: "كان",
    now: "الآن",
    save: "توفير",
    follow: "تابعنا",
    soon: "قريباً",
    appSoon: "رابط تحميل التطبيق سيتوفر قريباً",
    webAppSoon: "رابط نسخة الويب سيتوفر قريباً",
    botSoon: "رابط البوت سيتوفر قريباً",
    ok: "حسناً",
    browse: "المسوّقون",
    browseTitle: "اختر مسوّقاً",
    noOffers: "لا توجد عروض مميزة حالياً. عد قريباً، فالعروض تتجدد يومياً.",
    error: "تعذّر تحميل الصفحة",
    retry: "إعادة المحاولة",
    trust: ["روابط رسمية", "تحديث يومي", "كوبونات مجربة"],
    ticker: ["كوبونات حصرية", "شحن مجاني", "عروض العملات", "تخفيضات اليوم", "أسعار نهائية"],
    count: "عرض",
  },
  en: {
    badge: "Real AliExpress deals",
    by: "Curated by",
    download: "Download the app",
    webApp: "Web app version",
    bot: "Telegram bot",
    offers: "Hand-picked right now",
    offersSub: "Final prices after coupons and coin discounts",
    was: "Was",
    now: "Now",
    save: "Save",
    follow: "Follow",
    soon: "Soon",
    appSoon: "The application download link will be available soon.",
    webAppSoon: "The web app link will be available soon.",
    botSoon: "The Telegram bot link will be available soon.",
    ok: "Got it",
    browse: "Marketers",
    browseTitle: "Pick a marketer",
    noOffers: "No featured deals right now. Check back soon — offers refresh daily.",
    error: "We couldn't load this page",
    retry: "Try again",
    trust: ["Official links", "Updated daily", "Tested coupons"],
    ticker: ["Exclusive coupons", "Free shipping", "Coin deals", "Today's drops", "Final prices"],
    count: "deals",
  },
};

function num(s: string) {
  const n = parseFloat(String(s).replace(/[^\d.]/g, ""));
  return isNaN(n) ? null : n;
}

export default function Landing() {
  const params = useParams<{ utilisateur?: string }>();
  const id = params.utilisateur || "00000";
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem("lang") as Lang) || "ar");
  const [notice, setNotice] = useState<null | "app" | "web" | "bot">(null);
  const [dirOpen, setDirOpen] = useState(false);
  const t = T[lang];
  const rtl = lang === "ar";

  useEffect(() => {
    document.documentElement.dir = rtl ? "rtl" : "ltr";
    document.documentElement.lang = lang;
    localStorage.setItem("lang", lang);
  }, [lang, rtl]);

  const { data, isLoading, isError, refetch } = useGetLandingPageData(id, {
    query: { enabled: !!id, queryKey: getGetLandingPageDataQueryKey(id) },
  });
  const { data: list } = useListLandingMarketers();

  const socials = data
    ? [
        { k: "telegram", href: data.social_links.telegram_link, Icon: SiTelegram, label: "Telegram" },
        { k: "facebook", href: data.social_links.facebook_link, Icon: SiFacebook, label: "Facebook" },
        { k: "instagram", href: data.social_links.instagram_link, Icon: SiInstagram, label: "Instagram" },
        { k: "bot", href: data.social_links.bot_link, Icon: Send, label: "Bot" },
      ].filter((s) => s.href && s.href.trim())
    : [];

  const onApp = () => {
    if (data?.has_app_link && data.link_app) window.open(data.link_app, "_blank", "noopener");
    else setNotice("app");
  };
  const onBot = () => {
    if (data?.has_bot_link && data.link_bot) window.open(data.link_bot, "_blank", "noopener");
    else setNotice("bot");
  };
  const onWebApp = () => {
    if (data?.has_app_web_link && data.link_app_web) {
      window.open(data.link_app_web, "_blank", "noopener");
    } else {
      setNotice("web");
    }
  };

  const message = data ? (rtl ? data.sharing_ar : data.sharing_en) || (rtl ? data.sharing_en : data.sharing_ar) : "";

  return (
    <div dir={rtl ? "rtl" : "ltr"} className="grain min-h-[100dvh] bg-background text-foreground overflow-x-hidden">
      {/* top bar */}
      <header className="sticky top-0 z-40 backdrop-blur-md bg-background/80 border-b border-border/60">
        <div className="mx-auto max-w-6xl px-4 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="h-9 w-9 shrink-0 rounded-xl bg-primary grid place-items-center text-primary-foreground font-display font-extrabold text-lg rotate-[-6deg] shadow-[0_6px_0_-1px_hsl(222_35%_11%)]">%</div>
            <span className="font-display font-extrabold tracking-tight truncate" data-testid="text-brand">
              {data?.user_name ?? "Offres 365"}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              data-testid="button-directory"
              onClick={() => setDirOpen(true)}
              className="hidden sm:inline-flex items-center gap-1.5 h-9 px-3 rounded-full text-sm font-semibold text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
            >
              <Users className="h-4 w-4" /> {t.browse}
            </button>
            <button
              data-testid="button-language"
              onClick={() => setLang(rtl ? "en" : "ar")}
              className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-full bg-secondary text-secondary-foreground text-sm font-bold active:scale-95 transition-transform"
            >
              <Globe className="h-4 w-4" /> {rtl ? "English" : "العربية"}
            </button>
          </div>
        </div>
      </header>

      {isError ? (
        <div className="mx-auto max-w-md px-6 py-28 text-center rise">
          <div className="mx-auto h-16 w-16 rounded-2xl bg-muted grid place-items-center mb-5"><X className="h-7 w-7 text-destructive" /></div>
          <h1 className="font-display text-2xl font-extrabold mb-4">{t.error}</h1>
          <button data-testid="button-retry" onClick={() => refetch()} className="inline-flex items-center gap-2 h-11 px-5 rounded-full bg-primary text-primary-foreground font-bold">
            <RotateCw className="h-4 w-4" /> {t.retry}
          </button>
        </div>
      ) : (
        <>
          {/* HERO */}
          <section className="relative">
            <div className="absolute inset-x-0 top-0 h-[560px] bg-[radial-gradient(ellipse_at_70%_0%,hsl(28_100%_62%/.45),transparent_60%),radial-gradient(ellipse_at_10%_30%,hsl(350_90%_60%/.18),transparent_55%)] pointer-events-none" />
            <div className="relative mx-auto max-w-6xl px-4 pt-10 pb-14 md:pt-20 md:pb-24 grid md:grid-cols-[1.15fr_.85fr] gap-12 items-center">
              <div>
                <div className="rise inline-flex items-center gap-2 rounded-full border border-primary/30 bg-card/70 px-3 py-1 text-xs font-bold text-primary" style={{ animationDelay: "40ms" }}>
                  <span className="h-1.5 w-1.5 rounded-full bg-accent animate-pulse" /> {t.badge}
                </div>
                {isLoading ? (
                  <div className="mt-6 space-y-4">
                    <Skeleton className="h-14 w-4/5 bg-muted" />
                    <Skeleton className="h-5 w-full bg-muted" />
                    <Skeleton className="h-5 w-2/3 bg-muted" />
                  </div>
                ) : (
                  <>
                    <p className="rise mt-6 text-sm font-semibold text-muted-foreground" style={{ animationDelay: "100ms" }}>{t.by}</p>
                    <h1 data-testid="text-user-name" className="rise font-display font-extrabold tracking-tight leading-[1.02] text-5xl sm:text-6xl md:text-7xl" style={{ animationDelay: "160ms" }}>
                      {data?.user_name}
                      <span className="text-primary">.</span>
                    </h1>
                    <p data-testid="text-sharing" className="rise mt-5 text-lg md:text-xl leading-relaxed text-foreground/75 max-w-xl whitespace-pre-line" style={{ animationDelay: "240ms" }}>
                      {message}
                    </p>
                  </>
                )}
                <div className="rise mt-8 flex flex-col sm:flex-row gap-3" style={{ animationDelay: "320ms" }}>
                  <button
                    data-testid="button-download-app"
                    onClick={onApp}
                    disabled={isLoading}
                    className="group relative inline-flex items-center justify-center gap-3 h-14 px-7 rounded-2xl bg-primary text-primary-foreground font-extrabold text-lg shadow-[0_6px_0_0_hsl(222_35%_11%)] hover:-translate-y-0.5 active:translate-y-1 active:shadow-[0_2px_0_0_hsl(222_35%_11%)] transition-all disabled:opacity-60"
                  >
                    <Download className="h-5 w-5 group-hover:translate-y-0.5 transition-transform" /> {t.download}
                    {data && !data.has_app_link && <span className="rounded-full bg-primary-foreground/20 px-2 py-0.5 text-[11px] font-bold">{t.soon}</span>}
                  </button>
                  <button
                    data-testid="button-web-app"
                    onClick={onWebApp}
                    disabled={isLoading}
                    className="group inline-flex items-center justify-center gap-3 h-14 px-7 rounded-2xl bg-card text-card-foreground font-extrabold text-lg border border-card-border shadow-[0_6px_0_0_hsl(222_35%_11%/0.12)] hover:-translate-y-0.5 active:translate-y-1 transition-all disabled:opacity-60"
                  >
                    <Globe className="h-5 w-5" /> {t.webApp}
                    {data && !data.has_app_web_link && <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] font-bold">{t.soon}</span>}
                  </button>
                  <button
                    data-testid="button-telegram-bot"
                    onClick={onBot}
                    disabled={isLoading}
                    className="group inline-flex items-center justify-center gap-3 h-14 px-7 rounded-2xl bg-secondary text-secondary-foreground font-extrabold text-lg shadow-[0_6px_0_0_hsl(18_96%_52%)] hover:-translate-y-0.5 active:translate-y-1 active:shadow-[0_2px_0_0_hsl(18_96%_52%)] transition-all disabled:opacity-60"
                  >
                    <SiTelegram className="h-5 w-5" /> {t.bot}
                    {data && !data.has_bot_link && <span className="rounded-full bg-secondary-foreground/15 px-2 py-0.5 text-[11px] font-bold">{t.soon}</span>}
                  </button>
                </div>
                <div className="rise mt-7 flex flex-wrap gap-x-5 gap-y-2 text-sm font-semibold text-muted-foreground" style={{ animationDelay: "400ms" }}>
                  {[ShieldCheck, Clock, Tag].map((I, i) => (
                    <span key={i} className="inline-flex items-center gap-1.5"><I className="h-4 w-4 text-accent" />{t.trust[i]}</span>
                  ))}
                </div>
              </div>

              {/* coupon visual */}
              <div className="rise relative hidden md:block" style={{ animationDelay: "280ms" }}>
                <div className="floaty">
                  <div className="ticket relative rounded-3xl bg-primary text-primary-foreground p-8 rotate-[4deg] shadow-2xl">
                    <div className="text-xs font-bold uppercase tracking-[.2em] opacity-80">AliExpress</div>
                    <div className="font-display font-extrabold text-[7rem] leading-none mt-2">-{data?.featured_offers_count ? Math.min(87, 40 + data.featured_offers_count * 3) : 63}%</div>
                    <div className="mt-6 border-t-2 border-dashed border-primary-foreground/40 pt-4 flex justify-between items-center font-mono text-sm">
                      <span>CODE</span><span className="font-bold tracking-widest">{id}</span>
                    </div>
                  </div>
                </div>
                <div className="absolute -bottom-6 start-[-1.5rem] rounded-2xl bg-card border border-card-border px-4 py-3 shadow-xl rotate-[-5deg]">
                  <div className="text-xs text-muted-foreground font-semibold">{t.offers}</div>
                  <div className="font-display text-2xl font-extrabold text-accent">{data?.featured_offers_count ?? 0} <span className="text-sm text-foreground">{t.count}</span></div>
                </div>
              </div>
            </div>
          </section>

          {/* ticker */}
          <div className="bg-secondary text-secondary-foreground py-3 overflow-hidden" dir="ltr">
            <div className="marquee flex w-max gap-10 font-display font-extrabold text-lg whitespace-nowrap">
              {[...t.ticker, ...t.ticker, ...t.ticker, ...t.ticker].map((w, i) => (
                <span key={i} className="flex items-center gap-10">{w}<Zap className="h-4 w-4 text-primary fill-primary" /></span>
              ))}
            </div>
          </div>

          {/* OFFERS */}
          <section className="mx-auto max-w-6xl px-4 py-16 md:py-24">
            <div className="flex items-end justify-between gap-4 mb-8">
              <div>
                <h2 className="font-display text-3xl md:text-5xl font-extrabold tracking-tight">{t.offers}</h2>
                <p className="mt-2 text-muted-foreground font-medium">{t.offersSub}</p>
              </div>
              {data && <span data-testid="text-offers-count" className="font-mono text-sm font-bold rounded-full bg-accent/10 text-accent px-3 py-1">{data.featured_offers_count}</span>}
            </div>
            {isLoading ? (
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-44 rounded-3xl bg-muted" />)}
              </div>
            ) : data && data.featured_offers.length ? (
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {data.featured_offers.map((o, i) => {
                  const a = num(o.current_price), b = num(o.final_price);
                  const pct = a && b && a > b ? Math.round(((a - b) / a) * 100) : null;
                  return (
                    <article
                      key={o.id}
                      data-testid={`card-offer-${o.id}`}
                      className={`rise group relative rounded-3xl bg-card border border-card-border p-5 hover:-translate-y-1 hover:shadow-[0_18px_40px_-18px_hsl(18_96%_40%/.45)] transition-all ${i === 0 ? "lg:col-span-2 lg:row-span-1" : ""}`}
                      style={{ animationDelay: `${80 + i * 70}ms` }}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <span className="rounded-full bg-muted px-2.5 py-1 text-[11px] font-bold font-mono uppercase">{o.country}</span>
                        {pct !== null && <span className="rounded-lg bg-accent text-accent-foreground px-2 py-1 text-xs font-extrabold">-{pct}%</span>}
                      </div>
                      <h3 className="mt-4 font-bold leading-snug line-clamp-2 min-h-[2.75rem]" data-testid={`text-offer-title-${o.id}`}>{o.title}</h3>
                      <div className="mt-5 flex items-end justify-between gap-2 border-t border-dashed border-border pt-4">
                        <div>
                          <div className="text-[11px] font-semibold text-muted-foreground">{t.was}</div>
                          <div className="font-mono text-sm text-muted-foreground line-through">{o.current_price}</div>
                        </div>
                        <div className="text-end">
                          <div className="text-[11px] font-semibold text-accent">{t.now}</div>
                          <div className="font-mono text-2xl font-bold text-primary" data-testid={`text-offer-price-${o.id}`}>{o.final_price}</div>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            ) : (
              <div className="rounded-3xl border-2 border-dashed border-border p-12 text-center">
                <Tag className="mx-auto h-8 w-8 text-primary mb-3" />
                <p className="font-semibold text-muted-foreground max-w-sm mx-auto">{t.noOffers}</p>
              </div>
            )}
          </section>

          {/* CTA band */}
          <section className="mx-auto max-w-6xl px-4 pb-16">
            <div className="relative overflow-hidden rounded-[2rem] bg-primary text-primary-foreground p-8 md:p-12 grid md:grid-cols-[1fr_auto] gap-8 items-center">
              <div className="absolute -end-16 -top-16 h-64 w-64 rounded-full border-[28px] border-primary-foreground/10" />
              <div className="relative">
                <h2 className="font-display text-3xl md:text-4xl font-extrabold">{data?.user_name}</h2>
                {socials.length > 0 && (
                  <div className="mt-5 flex flex-wrap gap-2 items-center">
                    <span className="text-sm font-bold opacity-80 me-1">{t.follow}</span>
                    {socials.map((s) => (
                      <a key={s.k} href={s.href} target="_blank" rel="noopener noreferrer" data-testid={`link-social-${s.k}`}
                        className="inline-flex items-center gap-2 h-10 px-4 rounded-full bg-primary-foreground/15 hover:bg-primary-foreground hover:text-primary font-bold text-sm transition-colors">
                        <s.Icon className="h-4 w-4" /> {s.label} <ArrowUpRight className="h-3.5 w-3.5 rtl:-scale-x-100" />
                      </a>
                    ))}
                  </div>
                )}
              </div>
              <div className="relative flex flex-col sm:flex-row md:flex-col gap-3">
                <button data-testid="button-download-app-bottom" onClick={onApp} className="inline-flex items-center justify-center gap-2 h-12 px-6 rounded-xl bg-secondary text-secondary-foreground font-extrabold active:scale-95 transition-transform">
                  <Download className="h-4 w-4" /> {t.download}
                </button>
                <button data-testid="button-web-app-bottom" onClick={onWebApp} className="inline-flex items-center justify-center gap-2 h-12 px-6 rounded-xl bg-background text-foreground font-extrabold active:scale-95 transition-transform">
                  <Globe className="h-4 w-4" /> {t.webApp}
                </button>
                <button data-testid="button-telegram-bot-bottom" onClick={onBot} className="inline-flex items-center justify-center gap-2 h-12 px-6 rounded-xl bg-background text-foreground font-extrabold active:scale-95 transition-transform">
                  <SiTelegram className="h-4 w-4" /> {t.bot}
                </button>
              </div>
            </div>
          </section>

          <footer className="border-t border-border py-8 text-center text-sm text-muted-foreground font-medium">
            <button onClick={() => setDirOpen(true)} data-testid="button-directory-footer" className="underline underline-offset-4 hover:text-primary">{t.browse}</button>
            <span className="mx-2">·</span>
            <span className="font-mono">ID {data?.effective_modirateur_id ?? id}</span>
          </footer>
        </>
      )}

      {/* soon dialog */}
      <Dialog open={notice !== null} onOpenChange={(o) => !o && setNotice(null)}>
        <DialogContent dir={rtl ? "rtl" : "ltr"} className="rounded-3xl border-card-border max-w-sm text-center">
          <div className="mx-auto h-14 w-14 rounded-2xl bg-primary/10 text-primary grid place-items-center">
            {notice === "bot" ? <SiTelegram className="h-6 w-6" /> : notice === "web" ? <Globe className="h-6 w-6" /> : <Clock className="h-6 w-6" />}
          </div>
          <DialogTitle className="font-display text-xl font-extrabold text-center">{t.soon}</DialogTitle>
          <DialogDescription data-testid="text-soon-message" className="text-base text-center text-foreground/75">
            {notice === "bot" ? t.botSoon : notice === "web" ? t.webAppSoon : t.appSoon}
          </DialogDescription>
          <button data-testid="button-close-notice" onClick={() => setNotice(null)} className="mt-2 h-11 rounded-xl bg-primary text-primary-foreground font-extrabold">{t.ok}</button>
        </DialogContent>
      </Dialog>

      {/* directory */}
      <Dialog open={dirOpen} onOpenChange={setDirOpen}>
        <DialogContent dir={rtl ? "rtl" : "ltr"} className="rounded-3xl max-w-md">
          <DialogTitle className="font-display text-xl font-extrabold">{t.browseTitle}</DialogTitle>
          <DialogDescription className="sr-only">{t.browse}</DialogDescription>
          <div className="max-h-[60vh] overflow-y-auto -mx-2 space-y-1">
            {list?.marketers.map((m) => (
              <Link
                key={m.modirateur_id}
                href={`/${encodeURIComponent(m.utilisateur || m.modirateur_id)}`}
                onClick={() => setDirOpen(false)}
                data-testid={`link-marketer-${m.modirateur_id}`}
                className={`flex items-center justify-between gap-3 rounded-xl px-3 py-2.5 hover:bg-muted transition-colors ${m.utilisateur === id || m.modirateur_id === id ? "bg-primary/10" : ""}`}
              >
                <span className="font-bold truncate">{m.user_name}</span>
                <span className="font-mono text-xs text-muted-foreground">{m.utilisateur || m.modirateur_id}</span>
              </Link>
            )) ?? [0, 1, 2].map((i) => <Skeleton key={i} className="h-10 bg-muted" />)}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
