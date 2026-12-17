import { useEffect, useState } from "react";
import { Link, useParams } from "wouter";
import {
  useGetLandingPageData,
  getGetLandingPageDataQueryKey,
  useListLandingMarketers,
} from "@workspace/api-client-react";
import {
  Download,
  Globe,
  RotateCw,
  Headset,
  X,
  Smartphone,
  ArrowDownToLine,
  Crown,
} from "lucide-react";
import { SiTelegram, SiFacebook, SiInstagram } from "react-icons/si";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";

type Lang = "ar" | "en";

const T = {
  ar: {
    bylineLine1: "اكتشف أفضل عروض وأكواد خصم عبر",
    bylineApp: "تطبيق",
    download: "تحميل التطبيق",
    webApp: "رابط التطبيق (نسخة الويب)",
    bot: "بوت تيليجرام",
    follow: "تابعنا على",
    instagram: "انستغرام",
    facebook: "صفحتنا على الفايسبوك",
    telegram: "قناتنا على التلجرام",
    footer: "كن دائما في المقدمة مع",
    supportLine1: "دعم فني",
    supportLine2: "24/24",
    trustedLine1: "عروض مضمونة",
    trustedLine2: "ومحدثة يوميا",
    smartLine1: "أسرع طريقة",
    smartLine2: "للتسوق الذكي",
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
    bylineLine1: "Discover the best deals & promo codes on",
    bylineApp: "App",
    download: "Download the App",
    webApp: "Web App Version",
    bot: "Telegram Bot",
    follow: "Follow us on",
    instagram: "Instagram",
    facebook: "Facebook Page",
    telegram: "Telegram Channel",
    footer: "Always stay ahead with",
    supportLine1: "Technical Support",
    supportLine2: "24/7",
    trustedLine1: "Verified Deals",
    trustedLine2: "Updated Daily",
    smartLine1: "Fastest Way",
    smartLine2: "to Shop Smart",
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

function LandingBackdrop() {
  return (
    <div className="o365-backdrop" aria-hidden="true">
      <svg className="o365-wave-top" viewBox="0 0 600 320" preserveAspectRatio="none">
        <defs>
          <linearGradient id="o365TopGrad" x1="0%" y1="0%" x2="100%" y2="85%">
            <stop offset="0%" stopColor="#FF5900" />
            <stop offset="52%" stopColor="#FF8A00" />
            <stop offset="100%" stopColor="#FFC12B" />
          </linearGradient>
          <linearGradient id="o365TopRibbon" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FF6B00" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#FFB000" stopOpacity="0.15" />
          </linearGradient>
        </defs>
        <path
          d="M0,0 L405,0 C330,65 240,128 130,172 C75,194 30,224 0,262 Z"
          fill="url(#o365TopGrad)"
        />
        <path
          d="M0,0 L330,0 C250,55 155,108 65,152 C35,166 15,180 0,198 Z"
          fill="url(#o365TopRibbon)"
        />
      </svg>

      <svg className="o365-wave-mid-right" viewBox="0 0 260 520" preserveAspectRatio="none">
        <defs>
          <linearGradient id="o365SideGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FFB84D" stopOpacity="0.42" />
            <stop offset="55%" stopColor="#FF851B" stopOpacity="0.62" />
            <stop offset="100%" stopColor="#FF5500" stopOpacity="0.72" />
          </linearGradient>
        </defs>
        <path
          d="M260,30 C215,115 190,195 160,290 C138,360 155,455 260,520 L260,30 Z"
          fill="url(#o365SideGrad)"
        />
      </svg>

      <svg className="o365-wave-mid-left" viewBox="0 0 240 460" preserveAspectRatio="none">
        <defs>
          <linearGradient id="o365LeftGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FF9D2E" stopOpacity="0.45" />
            <stop offset="100%" stopColor="#FF5900" stopOpacity="0.82" />
          </linearGradient>
        </defs>
        <path
          d="M0,25 C48,88 78,165 92,250 C106,338 80,415 0,460 Z"
          fill="url(#o365LeftGrad)"
        />
      </svg>
    </div>
  );
}

function Offers365Wordmark() {
  return (
    <div className="o365-logo" aria-label="Offers 365">
      <h1 className="o365-logo-offers">Offers</h1>
      <div className="o365-logo-365-wrap">
        <svg className="o365-logo-swoosh" viewBox="0 0 260 105" aria-hidden="true">
          <defs>
            <linearGradient id="o365PillGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFA200" />
              <stop offset="55%" stopColor="#FF6B00" />
              <stop offset="100%" stopColor="#F04400" />
            </linearGradient>
          </defs>
          <ellipse
            cx="132"
            cy="53"
            rx="108"
            ry="38"
            transform="rotate(-7 132 53)"
            fill="url(#o365PillGrad)"
          />
          <path
            d="M36,36 C12,50 10,74 34,86 C74,104 176,98 228,74 C252,62 254,40 236,28"
            fill="none"
            stroke="#FF6B00"
            strokeWidth="6.5"
            strokeLinecap="round"
          />
        </svg>
        <span className="o365-logo-365">365</span>
      </div>
    </div>
  );
}

function ShoppingIllustration({ label }: { label: string }) {
  return (
    <div className="o365-shopping-art" data-testid="illustration-shopping">
      <svg className="o365-burst o365-burst-left" viewBox="0 0 56 64" aria-hidden="true">
        <polygon points="8,24 44,10 38,24" fill="#FFA200" stroke="#FF6B00" strokeWidth="2" strokeLinejoin="round" />
        <polygon points="4,40 42,32 34,46" fill="#FF9200" stroke="#FF5E00" strokeWidth="2" strokeLinejoin="round" />
        <polygon points="14,56 46,50 38,60" fill="#FFB21A" stroke="#FF6B00" strokeWidth="2" strokeLinejoin="round" />
      </svg>
      <img
        src={`${import.meta.env.BASE_URL}landing-shopping-art.png`}
        alt={label}
        className="o365-shopping-img"
      />
      <svg className="o365-burst o365-burst-right" viewBox="0 0 48 56" aria-hidden="true">
        <polygon points="6,18 38,4 28,22" fill="#FFA200" stroke="#FF6B00" strokeWidth="2" strokeLinejoin="round" />
        <polygon points="10,36 44,26 36,42" fill="#FF9200" stroke="#FF5E00" strokeWidth="2" strokeLinejoin="round" />
      </svg>
    </div>
  );
}

function ShieldCheckBadge() {
  return (
    <svg className="h-9 w-9" viewBox="0 0 36 36" aria-hidden="true">
      <path
        d="M18 3L5.5 8v8.6c0 7.6 5.2 14.3 12.5 16.4 7.3-2.1 12.5-8.8 12.5-16.4V8L18 3z"
        fill="#22C55E"
      />
      <path
        d="M13 18.2l3.4 3.4 6.8-7"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function LightningBadge() {
  return (
    <svg className="h-9 w-9" viewBox="0 0 36 36" aria-hidden="true">
      <path
        d="M20.5 3.5L8 20h8.5L15 32.5 28 16h-8.5l1-12.5z"
        fill="#FF6B00"
      />
    </svg>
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
        {
          k: "instagram",
          href: data.social_links.instagram_link,
          label: t.instagram,
          Icon: SiInstagram,
          tone: "linear-gradient(135deg, #F58529 0%, #DD2A7B 52%, #8134AF 100%)",
        },
        {
          k: "facebook",
          href: data.social_links.facebook_link,
          label: t.facebook,
          Icon: SiFacebook,
          tone: "#1877F2",
        },
        {
          k: "telegram",
          href: data.social_links.telegram_link,
          label: t.telegram,
          Icon: SiTelegram,
          tone: "#27A7E7",
        },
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

  const avatarSrc = marketerImage(data?.original_modirateur_id || id);
  const userName = data?.user_name || "Offers 365";

  return (
    <div dir={rtl ? "rtl" : "ltr"} className="o365-viewport">
      <div className="o365-canvas">
        <LandingBackdrop />

        <header className="o365-topbar">
          <button
            type="button"
            aria-label={rtl ? "Switch language to English" : "تغيير اللغة إلى العربية"}
            data-testid="button-language"
            onClick={() => setLang(rtl ? "en" : "ar")}
            className="o365-lang-pill o365-focus"
          >
            <Globe className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
            <span>{rtl ? "English" : "العربية"}</span>
          </button>

          <div className="o365-marketer-pill" data-testid="text-brand">
            <span aria-hidden="true" className="o365-marketer-dot" />
            <strong dir="auto" data-testid="text-username">
              {userName}
            </strong>
            {avatarSrc && !avatarFailed ? (
              <img
                className="o365-marketer-avatar"
                src={avatarSrc}
                alt={`${t.ariaAvatar}: ${userName}`}
                onError={() => setAvatarFailed(true)}
                data-testid="img-avatar"
              />
            ) : (
              <span
                className="o365-marketer-avatar-fallback"
                role="img"
                aria-label={`${t.ariaAvatar}: ${userName}`}
                data-testid="img-avatar"
              >
                {userName.slice(0, 1).toLocaleUpperCase()}
              </span>
            )}
          </div>
        </header>

        {isError ? (
          <main className="o365-error-box" role="alert" data-testid="status-load-error">
            <div className="mx-auto mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-white/90 text-destructive shadow-sm">
              <X className="h-6 w-6" />
            </div>
            <h1 className="font-display mb-4 text-2xl font-extrabold text-slate-900">{t.error}</h1>
            <button
              type="button"
              data-testid="button-retry"
              onClick={() => refetch()}
              className="o365-btn o365-btn-dark o365-focus mx-auto max-w-xs"
            >
              <RotateCw className="h-5 w-5" />
              <span>{t.retry}</span>
            </button>
          </main>
        ) : (
          <main className="o365-content">
            <section className="o365-hero" aria-label={userName}>
              <ShoppingIllustration label={t.shoppingArt} />

              <div className="o365-hero-right">
                <Offers365Wordmark />

                {isLoading ? (
                  <div className="mt-3 flex w-full flex-col items-center gap-2" aria-label="Loading marketer information">
                    <div className="h-4 w-44 animate-pulse rounded-full bg-[#ffd8b3]" />
                    <div className="h-5 w-32 animate-pulse rounded-full bg-[#ffd8b3]" />
                  </div>
                ) : (
                  <div className="o365-tagline" dir={rtl ? "rtl" : "ltr"} data-testid="text-sharing">
                    <p className="o365-tagline-line1">{t.bylineLine1}</p>
                    <p className="o365-tagline-line2">
                      {rtl ? (
                        <>
                          <span>{t.bylineApp} </span>
                          <strong dir="auto" data-testid="text-user-name">
                            {userName}
                          </strong>
                        </>
                      ) : (
                        <>
                          <strong dir="auto" data-testid="text-user-name">
                            {userName}
                          </strong>
                          <span> {t.bylineApp}</span>
                        </>
                      )}
                    </p>
                    <svg className="o365-tagline-underline" viewBox="0 0 180 12" aria-hidden="true">
                      <path
                        d="M8,9 Q90,1 172,7"
                        fill="none"
                        stroke="#FF6B00"
                        strokeWidth="3.5"
                        strokeLinecap="round"
                      />
                    </svg>
                  </div>
                )}
              </div>
            </section>

            <section className="o365-actions" aria-label={rtl ? "روابط التطبيق" : "App links"}>
              <button
                type="button"
                data-testid="button-download-app"
                onClick={onApp}
                disabled={isLoading}
                className="o365-btn o365-btn-primary o365-focus"
              >
                <Smartphone className="h-6 w-6 shrink-0" aria-hidden="true" />
                <span dir={rtl ? "rtl" : "ltr"}>{t.download}</span>
                <ArrowDownToLine className="h-6 w-6 shrink-0" aria-hidden="true" />
                {data && !data.has_app_link && <span className="sr-only">{t.soon}</span>}
              </button>

              <button
                type="button"
                data-testid="button-web-app"
                onClick={onWebApp}
                disabled={isLoading}
                className="o365-btn o365-btn-white o365-focus"
              >
                <span dir={rtl ? "rtl" : "ltr"}>{t.webApp}</span>
                <Globe className="h-6 w-6 shrink-0" aria-hidden="true" />
              </button>

              <button
                type="button"
                data-testid="button-telegram-bot"
                onClick={onBot}
                disabled={isLoading}
                className="o365-btn o365-btn-dark o365-focus"
              >
                <span dir={rtl ? "rtl" : "ltr"}>{t.bot}</span>
                <span className="o365-bot-circle" aria-hidden="true">
                  <SiTelegram className="h-[18px] w-[18px] text-[#0B1A33]" />
                </span>
              </button>
            </section>

            <section className="o365-perks" aria-label={rtl ? "مميزات الخدمة" : "Service benefits"}>
              <div className="o365-perk" data-testid="text-perk-support">
                <Headset className="h-9 w-9 text-[#FF6B00]" strokeWidth={2.2} aria-hidden="true" />
                <span dir={rtl ? "rtl" : "ltr"}>
                  {t.supportLine1}
                  <br />
                  {t.supportLine2}
                </span>
              </div>

              <div className="o365-perk" data-testid="text-perk-trust">
                <ShieldCheckBadge />
                <span dir={rtl ? "rtl" : "ltr"}>
                  {t.trustedLine1}
                  <br />
                  {t.trustedLine2}
                </span>
              </div>

              <div className="o365-perk" data-testid="text-perk-smart">
                <LightningBadge />
                <span dir={rtl ? "rtl" : "ltr"}>
                  {t.smartLine1}
                  <br />
                  {t.smartLine2}
                </span>
              </div>
            </section>

            {socials.length > 0 && (
              <section className="o365-social-card" aria-labelledby="social-title">
                <h2 className="o365-social-heading" id="social-title">
                  {t.follow}
                </h2>
                <div
                  className="o365-social-grid"
                  style={{ gridTemplateColumns: `repeat(${socials.length}, minmax(0, 1fr))` }}
                >
                  {socials.map(({ k, href, label, Icon, tone }) => (
                    <a
                      key={k}
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={label}
                      data-testid={`link-social-${k}`}
                      className="o365-social-link o365-focus"
                    >
                      <span className="o365-social-icon" style={{ background: tone }}>
                        <Icon className="h-8 w-8" aria-hidden="true" />
                      </span>
                      <span className="o365-social-pill" dir={rtl ? "rtl" : "ltr"}>
                        {label}
                      </span>
                    </a>
                  ))}
                </div>
              </section>
            )}
          </main>
        )}

        {!isError && (
          <footer className="o365-footer">
            <svg className="o365-footer-wave" viewBox="0 0 600 62" preserveAspectRatio="none" aria-hidden="true">
              <path
                d="M0,48 Q160,8 310,14 T600,6 L600,62 L0,62 Z"
                fill="#FF6B00"
              />
              <path
                d="M0,56 Q165,12 315,20 T600,12 L600,62 L0,62 Z"
                fill="#0B1A33"
              />
            </svg>
            <div className="o365-footer-body">
              <div className="o365-footer-line" data-testid="text-footer-name">
                <span className="o365-footer-dash" aria-hidden="true" />
                {rtl ? (
                  <>
                    <strong dir="auto">{userName}</strong>
                    <span dir="rtl">{t.footer}</span>
                    <Crown className="h-5 w-5 shrink-0 fill-[#FF981A] text-[#FF981A]" aria-hidden="true" />
                  </>
                ) : (
                  <>
                    <Crown className="h-5 w-5 shrink-0 fill-[#FF981A] text-[#FF981A]" aria-hidden="true" />
                    <span dir="ltr">{t.footer}</span>
                    <strong dir="auto">{userName}</strong>
                  </>
                )}
                <span className="o365-footer-dash" aria-hidden="true" />
              </div>

              <div className="o365-footer-meta">
                <span className="font-mono" data-testid="text-marketer-id">
                  ID {data?.effective_modirateur_id ?? id}
                </span>
                <span aria-hidden="true">·</span>
                <button
                  type="button"
                  onClick={() => setDirOpen(true)}
                  data-testid="button-directory-footer"
                  className="o365-directory-btn o365-focus"
                >
                  {t.browse}
                </button>
              </div>
            </div>
          </footer>
        )}
      </div>

      <Dialog open={notice !== null} onOpenChange={(o) => !o && setNotice(null)}>
        <DialogContent dir={rtl ? "rtl" : "ltr"} className="max-w-sm rounded-3xl border-card-border text-center">
          <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-primary/10 text-primary">
            {notice === "bot" ? (
              <SiTelegram className="h-6 w-6" />
            ) : notice === "web" ? (
              <Globe className="h-6 w-6" />
            ) : (
              <Download className="h-6 w-6" />
            )}
          </div>
          <DialogTitle className="text-center font-display text-xl font-extrabold">{t.soon}</DialogTitle>
          <DialogDescription data-testid="text-soon-message" className="text-center text-base text-foreground/75">
            {notice === "bot" ? t.botSoon : notice === "web" ? t.webAppSoon : t.appSoon}
          </DialogDescription>
          <button
            type="button"
            data-testid="button-close-notice"
            onClick={() => setNotice(null)}
            className="mt-2 h-11 rounded-xl bg-primary font-extrabold text-primary-foreground"
          >
            {t.ok}
          </button>
        </DialogContent>
      </Dialog>

      <Dialog open={dirOpen} onOpenChange={setDirOpen}>
        <DialogContent dir={rtl ? "rtl" : "ltr"} className="max-w-md rounded-3xl">
          <DialogTitle className="font-display text-xl font-extrabold">{t.browseTitle}</DialogTitle>
          <DialogDescription className="sr-only">{t.browse}</DialogDescription>
          <div className="max-h-[60vh] -mx-2 space-y-1 overflow-y-auto" data-testid="list-marketers">
            {isListLoading && [0, 1, 2].map((i) => <Skeleton key={i} className="h-11 bg-muted" />)}
            {isListError && (
              <p role="alert" className="px-3 py-4 text-sm text-destructive">
                {t.error}
              </p>
            )}
            {list?.marketers.map((m) => (
              <Link
                key={m.modirateur_id}
                href={`/${encodeURIComponent(m.utilisateur || m.modirateur_id)}`}
                onClick={() => setDirOpen(false)}
                data-testid={`link-marketer-${m.modirateur_id}`}
                className={`flex items-center justify-between gap-3 rounded-xl px-3 py-2.5 transition-colors hover:bg-muted ${
                  m.utilisateur === id || m.modirateur_id === id ? "bg-primary/10" : ""
                }`}
              >
                <span className="truncate font-bold">{m.user_name}</span>
                <span className="font-mono text-xs text-muted-foreground">{m.utilisateur || m.modirateur_id}</span>
              </Link>
            ))}
            {!isListLoading && !isListError && list?.marketers.length === 0 && (
              <p className="px-3 py-4 text-sm text-muted-foreground" data-testid="status-marketers-empty">
                {t.browseTitle}
              </p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
