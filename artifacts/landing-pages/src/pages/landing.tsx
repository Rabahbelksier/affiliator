import { useEffect, useState } from "react";
import { Link, useParams } from "wouter";
import {
  useGetLandingPageData,
  getGetLandingPageDataQueryKey,
  useListLandingMarketers,
} from "@workspace/api-client-react";
import { Download, Globe, RotateCw, ShieldCheck, Headset, Zap, X, Smartphone, ArrowDownToLine, Crown } from "lucide-react";
import { SiTelegram, SiFacebook, SiInstagram } from "react-icons/si";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

type Lang = "ar" | "en";

const T = {
  ar: {
    byline: "اكتشف أفضل العروض وأكواد الخصم عبر تطبيق",
    appName: "",
    download: "تحميل التطبيق",
    webApp: "رابط التطبيق (نسخة الويب)",
    bot: "بوت تيليجرام",
    follow: "تابعنا على",
    instagram: "انستغرام",
    facebook: "صفحتنا على الفيسبوك",
    telegram: "قناتنا على التليجرام",
    footer: "كن دائماً في المقدمة مع",
    support: "دعم فني 24/24",
    trusted: "عروض مضمونة ومحدّثة يومياً",
    smart: "أسرع طريقة للتسوق الذكي",
    soon: "قريباً",
    appSoon: "رابط تحميل التطبيق سيتوفر قريباً",
    webAppSoon: "رابط نسخة الويب سيتوفر قريباً",
    botSoon: "رابط البوت سيتوفر قريباً",
    ok: "حسناً",
    browse: "المسوّقون",
    browseTitle: "اختر مسوّقاً",
    error: "تعذّر تحميل الصفحة",
    retry: "إعادة المحاولة",
    ariaAvatar: "صورة المسوّق",
    shoppingArt: "حقيبة تسوق من AliExpress وعربة تسوق",
  },
  en: {
    byline: "Discover standout deals and voucher codes with",
    appName: "",
    download: "Download the app",
    webApp: "Open the web app",
    bot: "Telegram bot",
    follow: "Find us on",
    instagram: "Instagram",
    facebook: "Facebook page",
    telegram: "Telegram channel",
    footer: "Always one step ahead with",
    support: "Support, around the clock",
    trusted: "Verified deals, refreshed daily",
    smart: "A smarter way to shop",
    soon: "Coming soon",
    appSoon: "The application download link will be available soon.",
    webAppSoon: "The web app link will be available soon.",
    botSoon: "The Telegram bot link will be available soon.",
    ok: "Got it",
    browse: "Marketers",
    browseTitle: "Choose a marketer",
    error: "We couldn't load this page",
    retry: "Try again",
    ariaAvatar: "Marketer profile image",
    shoppingArt: "AliExpress shopping bag and cart",
  },
};

const marketerIcons = import.meta.glob("../../../mobile-app/assets/images/marketer-icons/*.png", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>;

function marketerImage(id?: string) {
  if (!id) return undefined;
  const entry = Object.entries(marketerIcons).find(([path]) => path.endsWith(`/${id}.png`));
  return entry?.[1];
}

function AliExpressShoppingIllustration({ label }: { label: string }) {
  return (
    <div className="landing-shopping-art" data-testid="illustration-shopping">
      <img src={`${import.meta.env.BASE_URL}landing-shopping-art.jpg`} alt={label} />
    </div>
  );
}

export default function Landing() {
  const params = useParams<{ utilisateur?: string }>();
  const id = params.utilisateur || "00000";
  const [lang, setLang] = useState<Lang>(() => {
    const stored = localStorage.getItem("lang");
    return stored === "en" ? "en" : "ar";
  });
  const [notice, setNotice] = useState<null | "app" | "web" | "bot">(null);
  const [dirOpen, setDirOpen] = useState(false);
  const [avatarFailed, setAvatarFailed] = useState(false);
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
  const { data: list, isLoading: isListLoading, isError: isListError } = useListLandingMarketers();

  useEffect(() => setAvatarFailed(false), [id, data?.original_modirateur_id]);

  const socials = data
    ? [
        { k: "instagram", href: data.social_links.instagram_link, label: t.instagram, Icon: SiInstagram, tone: "linear-gradient(135deg,#833ab4,#fd1d1d,#fcb045)" },
        { k: "facebook", href: data.social_links.facebook_link, label: t.facebook, Icon: SiFacebook, tone: "#1877f2" },
        { k: "telegram", href: data.social_links.telegram_link, label: t.telegram, Icon: SiTelegram, tone: "#24a1de" },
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
    if (data?.has_app_web_link && data.link_app_web) window.open(data.link_app_web, "_blank", "noopener");
    else setNotice("web");
  };
  const message = data ? (rtl ? data.sharing_ar : data.sharing_en) || (rtl ? data.sharing_en : data.sharing_ar) : "";
  const avatarSrc = marketerImage(data?.original_modirateur_id || id);
  const userName = data?.user_name || "Offres 365";

  return (
    <div dir={rtl ? "rtl" : "ltr"} className="landing-page min-h-[100dvh] overflow-x-hidden text-foreground">
      <div className="landing-shell">
        <header className="landing-top">
          <div className="landing-brand">
            <button type="button" aria-label={rtl ? "Switch language to English" : "تغيير اللغة إلى العربية"}
              data-testid="button-language" onClick={() => setLang(rtl ? "en" : "ar")} className="landing-lang landing-focus">
              <Globe className="h-4 w-4" aria-hidden="true" />{rtl ? "English" : "العربية"}
            </button>
            <div className="landing-user-chip" data-testid="text-brand">
              <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full bg-accent" />
              <strong dir="auto" data-testid="text-username">{userName}</strong>
              {avatarSrc && !avatarFailed ? (
                <img className="landing-user-avatar" src={avatarSrc} alt={`${t.ariaAvatar}: ${userName}`}
                  onError={() => setAvatarFailed(true)} data-testid="img-avatar" />
              ) : (
                <span className="landing-user-avatar-fallback" role="img" aria-label={`${t.ariaAvatar}: ${userName}`}
                  data-testid="img-avatar">{userName.slice(0, 1).toLocaleUpperCase()}</span>
              )}
            </div>
          </div>

          {isError ? (
            <div className="mx-auto max-w-md px-4 py-14 text-center" role="alert" data-testid="status-load-error">
              <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-white/80 text-destructive"><X className="h-6 w-6" /></div>
              <h1 className="font-display mb-4 text-2xl font-extrabold text-slate-900">{t.error}</h1>
              <button data-testid="button-retry" onClick={() => refetch()} className="landing-action landing-action-dark mx-auto max-w-xs">
                <RotateCw className="h-5 w-5" />{t.retry}
              </button>
            </div>
          ) : (
            <section className="landing-hero" aria-label={userName}>
              <div>
                <h1 className="landing-title" aria-label="Offers 365">
                  Offers
                  <span><em>365</em></span>
                </h1>
                {isLoading ? (
                  <div className="mt-5 space-y-3" aria-label="Loading marketer information">
                    <Skeleton className="h-5 w-4/5 bg-white/55" />
                    <Skeleton className="h-5 w-3/5 bg-white/55" />
                  </div>
                ) : (
                  <p className="landing-tagline" data-testid="text-sharing">
                    {message || t.byline}{" "}
                    <strong data-testid="text-user-name">{userName}</strong>
                    {message ? "" : ` ${t.appName}`}
                  </p>
                )}
              </div>
              <AliExpressShoppingIllustration label={t.shoppingArt} />
            </section>
          )}
        </header>

        {!isError && (
          <main className="landing-main">
            <section className="landing-actions" aria-label={rtl ? "روابط التطبيق" : "App links"}>
              <button type="button" data-testid="button-download-app" onClick={onApp} disabled={isLoading}
                className="landing-action landing-action-primary landing-focus">
                <Smartphone className="h-6 w-6" aria-hidden="true" />
                <span dir={rtl ? "rtl" : "ltr"}>{t.download}</span>
                <ArrowDownToLine className="h-6 w-6" aria-hidden="true" />
                {data && !data.has_app_link && <span className="sr-only">{t.soon}</span>}
              </button>
              <button type="button" data-testid="button-web-app" onClick={onWebApp} disabled={isLoading}
                className="landing-action landing-focus">
                <span dir={rtl ? "rtl" : "ltr"}>{t.webApp}</span><Globe className="h-6 w-6" aria-hidden="true" />
              </button>
              <button type="button" data-testid="button-telegram-bot" onClick={onBot} disabled={isLoading}
                className="landing-action landing-action-dark landing-focus">
                <span dir={rtl ? "rtl" : "ltr"}>{t.bot}</span><SiTelegram className="h-7 w-7" aria-hidden="true" />
              </button>
            </section>

            <section className="landing-perks" aria-label={rtl ? "مميزات الخدمة" : "Service benefits"}>
              <div className="landing-perk" data-testid="text-perk-support"><Headset className="h-8 w-8" aria-hidden="true" /><span dir={rtl ? "rtl" : "ltr"}>{t.support}</span></div>
              <div className="landing-perk" data-testid="text-perk-trust"><ShieldCheck className="h-8 w-8 text-accent" aria-hidden="true" /><span dir={rtl ? "rtl" : "ltr"}>{t.trusted}</span></div>
              <div className="landing-perk" data-testid="text-perk-smart"><Zap className="h-8 w-8" aria-hidden="true" /><span dir={rtl ? "rtl" : "ltr"}>{t.smart}</span></div>
            </section>

            {socials.length > 0 && (
              <section className="landing-social" aria-labelledby="social-title">
                <h2 className="landing-social-heading" id="social-title">{t.follow}</h2>
                <div className="landing-social-grid">
                  {socials.map(({ k, href, label, Icon, tone }) => (
                    <a key={k} href={href} target="_blank" rel="noopener noreferrer" aria-label={label}
                      data-testid={`link-social-${k}`} className="landing-social-link landing-focus">
                      <span className="landing-social-icon" style={{ background: tone }}><Icon className="h-8 w-8" aria-hidden="true" /></span>
                      <span className="landing-social-label" dir={rtl ? "rtl" : "ltr"}>{label}</span>
                    </a>
                  ))}
                </div>
              </section>
            )}
          </main>
        )}
      </div>

      {!isError && (
        <footer className="landing-footer">
          <div className="landing-footer-content" data-testid="text-footer-name">
            <strong dir="auto">{userName}</strong><span dir={rtl ? "rtl" : "ltr"}>{t.footer}</span><Crown className="h-5 w-5 text-amber-400" aria-hidden="true" />
          </div>
          <div className="mt-3 font-mono text-xs text-white/65" data-testid="text-marketer-id">
            ID {data?.effective_modirateur_id ?? id}
          </div>
          <button onClick={() => setDirOpen(true)} data-testid="button-directory-footer" className="landing-directory landing-focus">{t.browse}</button>
        </footer>
      )}

      <Dialog open={notice !== null} onOpenChange={(o) => !o && setNotice(null)}>
        <DialogContent dir={rtl ? "rtl" : "ltr"} className="max-w-sm rounded-3xl border-card-border text-center">
          <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-primary/10 text-primary">
            {notice === "bot" ? <SiTelegram className="h-6 w-6" /> : notice === "web" ? <Globe className="h-6 w-6" /> : <Download className="h-6 w-6" />}
          </div>
          <DialogTitle className="text-center font-display text-xl font-extrabold">{t.soon}</DialogTitle>
          <DialogDescription data-testid="text-soon-message" className="text-center text-base text-foreground/75">
            {notice === "bot" ? t.botSoon : notice === "web" ? t.webAppSoon : t.appSoon}
          </DialogDescription>
          <button data-testid="button-close-notice" onClick={() => setNotice(null)} className="mt-2 h-11 rounded-xl bg-primary font-extrabold text-primary-foreground">{t.ok}</button>
        </DialogContent>
      </Dialog>

      <Dialog open={dirOpen} onOpenChange={setDirOpen}>
        <DialogContent dir={rtl ? "rtl" : "ltr"} className="max-w-md rounded-3xl">
          <DialogTitle className="font-display text-xl font-extrabold">{t.browseTitle}</DialogTitle>
          <DialogDescription className="sr-only">{t.browse}</DialogDescription>
          <div className="max-h-[60vh] -mx-2 space-y-1 overflow-y-auto" data-testid="list-marketers">
            {isListLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-11 bg-muted" />)}
            {isListError && <p role="alert" className="px-3 py-4 text-sm text-destructive">{t.error}</p>}
            {list?.marketers.map((m) => (
              <Link key={m.modirateur_id} href={`/${encodeURIComponent(m.utilisateur || m.modirateur_id)}`}
                onClick={() => setDirOpen(false)} data-testid={`link-marketer-${m.modirateur_id}`}
                className={`flex items-center justify-between gap-3 rounded-xl px-3 py-2.5 transition-colors hover:bg-muted ${m.utilisateur === id || m.modirateur_id === id ? "bg-primary/10" : ""}`}>
                <span className="truncate font-bold">{m.user_name}</span>
                <span className="font-mono text-xs text-muted-foreground">{m.utilisateur || m.modirateur_id}</span>
              </Link>
            ))}
            {!isListLoading && !isListError && list?.marketers.length === 0 && (
              <p className="px-3 py-4 text-sm text-muted-foreground" data-testid="status-marketers-empty">{t.browseTitle}</p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
