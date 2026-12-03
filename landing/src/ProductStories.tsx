import { useState } from 'react'
import type { Copy, Lang } from './copy'
import { Brand } from './BrandIdentity'
import { PhoneFrame } from './PhoneFrame'
import {
  CalendarIcon,
  ChatIcon,
  CheckIcon,
  ExampleLabel,
  ImageIcon,
  SectionHeader,
  SettingsIcon,
  UsersIcon,
} from './ui'

type Story = {
  tab: string
  label: string
  question: string
  work: string
  reply: string
  result: string
  note: string
}
type StoryCopy = {
  eyebrow: string
  title: string
  body: string
  example: string
  working: string
  result: string
  stories: Story[]
  capabilities: {
    eyebrow: string
    title: string
    body: string
    languageTitle: string
    languageBody: string
    cards: { title: string; body: string; tag: string }[]
  }
  channel: {
    whatsappTitle: string
    whatsappMessage: string
    whatsappDetail: string
    whatsappNote: string
    appTitle: string
    appItems: string[]
    appNote: string
  }
}

const storiesCopy: Record<Lang, StoryCopy> = {
  tr: {
    eyebrow: 'Bir yanıttan fazlası',
    title: 'Konuşma ilerlesin. İşler tamamlansın.',
    body: 'Soruyu yanıtlamak başlangıç. Pivoris müşterinin ilgisini özel sohbete taşır, randevu talebini işler ve işletmenizdeki değişiklikleri takip eder.',
    example: 'Örnek akış · Canlı işlem yapılmaz',
    working: 'Pivoris ne yapar?',
    result: 'İşletmeniz için sonucu',
    stories: [
      {
        tab: 'Yorumdan DM’e',
        label: 'Instagram yorumu',
        question: '“Bu keten ceketin fiyatı nedir?”',
        work: 'Fiyat sorusunu tanır; doğrulanmış fiyatı uygun özel yanıtla iletir.',
        reply: 'Merhaba! Keten ceketimiz 2.450 ₺; 2.000 ₺ üzeri siparişlerde kargo ücretsiz.',
        result: 'Yorumdaki ilgi, özel konuşmaya dönüşür.',
        note: 'Uygun yorumlarda, hesap izinleri ve özel yanıt yetkisiyle çalışır. Fiyat herkese açık yorumda paylaşılmaz.',
      },
      {
        tab: 'Mesajdan randevuya',
        label: 'Instagram DM',
        question: '“Yarın 14:00’te kedim için aşı randevusu alabilir miyim?”',
        work: 'Bağlı takvimde müsaitliği kontrol eder, randevu talebini kararınıza sunar ve onaylanınca müşteriyi bilgilendirir.',
        reply: 'Kedinizin aşı randevusu yarın 14:00–14:30 için oluşturuldu.',
        result: 'Mesaj, takvimde kayıtlı bir randevuya dönüşür.',
        note: 'Randevu oluşturma, değiştirme ve iptal işlemleri kararınızla yapılır; takvim bağlantısı gerekir.',
      },
      {
        tab: 'Story yanıtı ve etiket',
        label: 'Yayınladığınız Story’ye yanıt',
        question: '“Bu pastadan 24 Aralık için sipariş verebilir miyim?”',
        work: 'Yayınladığınız Story’nin içeriğini bağlama alarak yanıt hazırlar; etiketlemelerde teşekkür şablonunuzu onayınıza sunar.',
        reply: 'Merhaba! Yılbaşı pastası siparişlerini 20 Aralık’a kadar alıyoruz; 24 Aralık teslimi uygun.',
        result: 'Story etkileşimleri bağlamını kaybetmeden konuşmaya dönüşür.',
        note: 'Yalnızca işletmenizin yayınladığı Story bağlamı kullanılır; etiket teşekkürleri onayınızla gider.',
      },
    ],
    capabilities: {
      eyebrow: 'İşletmenizi tanıyan asistan',
      title: 'Hazır yanıtlardan çok daha fazlası.',
      body: 'Müşterinizin dilini, sesli mesajını, fotoğrafını ve geçmiş tercihlerini işin bağlamında ele alır.',
      languageTitle: 'Beş dilde müşteri iletişimi',
      languageBody:
        'Türkçe, İngilizce, Almanca, Rusça ve Arapça. Yanıt dillerini seçin; müşterinizle kendi dilinde konuşun.',
      cards: [
        {
          title: 'Sesli mesajları ve fotoğrafları özetler',
          body: 'Sesli mesajları yazıya çevirir (yanıtlar onayınızla gider); müşteri fotoğraflarını özetleyip size yönlendirir.',
          tag: 'Sesli mesaj + görsel özeti',
        },
        {
          title: 'Müşteriyi ve üslubunuzu hatırlar',
          body: 'Müşteri tercihlerini korur; samimi ya da resmî dil, uzunluk ve emoji kullanımı işletmenize uyarlanır.',
          tag: 'Müşteri hafızası + üslup',
        },
        {
          title: 'Geri dönüş bekleyenleri listeler',
          body: 'Fiyat sorup henüz randevuya dönüşmeyen müşterileri görün, CSV indirin ve isteğe bağlı takip taslağı hazırlatın.',
          tag: 'Müşteri listesi + takip',
        },
      ],
    },
    channel: {
      whatsappTitle: 'Onay ve bildirimler',
      whatsappMessage:
        'Yeni randevu talebi: @selin.k yarın 15:30 için müsaitlik sordu. Takvimde yer açık.',
      whatsappDetail: 'Desteklenen mesajlaşma penceresinde tek dokunuşla onaylayın veya reddedin.',
      whatsappNote:
        'WhatsApp bildirim ve onay butonları içindir; serbest metinle komutlar Telegram’dadır.',
      appTitle: 'İşletmeniz tek yerde',
      appItems: [
        'Gelen kutusu ve konuşmalar',
        'İçerik takvimi ve yayınlar',
        'Randevular ve müşteri listesi',
        'Ana ekrana eklenebilir (PWA) + Web Push bildirimleri',
      ],
      appNote:
        'Ana ekrana ekleyip Telegram veya WhatsApp olmadan da anlık bildirim alabilirsiniz.',
    },
  },
  en: {
    eyebrow: 'Beyond a reply',
    title: 'Move the conversation forward. Get the work done.',
    body: 'Answering is the start. Pivoris moves customer interest into private chat, handles appointment requests and tracks changes across your business.',
    example: 'Example workflow · No live actions',
    working: 'What does Pivoris do?',
    result: 'What it means for your business',
    stories: [
      {
        tab: 'Comment to DM',
        label: 'Instagram comment',
        question: '“How much is this linen jacket?”',
        work: 'Recognises the pricing question and sends the verified price through an eligible private reply.',
        reply: 'Hi! The linen jacket is $95, and shipping is free on orders over $75.',
        result: 'Interest under a post becomes a private conversation.',
        note: 'Requires an eligible comment, account permissions and private-reply authority. Prices are not shared in public comments.',
      },
      {
        tab: 'Message to appointment',
        label: 'Instagram DM',
        question: '“Can I book my cat’s vaccination for tomorrow at 14:00?”',
        work: 'Checks your connected calendar, brings the request for your decision and confirms with the customer.',
        reply: 'Your cat’s vaccination is booked for tomorrow, 14:00–14:30.',
        result: 'A message becomes an appointment in your calendar.',
        note: 'Booking, rescheduling and cancellation require your decision; a calendar connection is needed.',
      },
      {
        tab: 'Story reply & mention',
        label: 'Reply to your published Story',
        question: '“Can I order this cake for 24 December?”',
        work: 'Uses your published Story’s details to draft a reply, and prepares your thank-you template on Story mentions.',
        reply: 'Hi! We take holiday cake orders until 20 December, so delivery on the 24th works.',
        result: 'Story engagement turns into a grounded conversation.',
        note: 'Only context from your own published Stories is used; mention thank-yous require approval.',
      },
    ],
    capabilities: {
      eyebrow: 'An assistant that knows your business',
      title: 'Much more than canned replies.',
      body: 'Handles your customer’s language, voice notes, photos and preferences safely in context.',
      languageTitle: 'Customer replies in five languages',
      languageBody:
        'Turkish, English, German, Russian and Arabic. Enable the languages your business needs.',
      cards: [
        {
          title: 'Summarises voice notes and photos',
          body: 'Transcribes voice notes (replies require your review) and summarises customer photos before handing off to you.',
          tag: 'Voice notes + photo summaries',
        },
        {
          title: 'Remembers customers and your voice',
          body: 'Retains customer preferences while matching your warm or formal tone, length and emoji style.',
          tag: 'Customer memory + voice',
        },
        {
          title: 'Lists leads needing follow-up',
          body: 'See price or booking enquiries that have not converted yet, export CSVs and prepare optional follow-up drafts.',
          tag: 'Customer list + follow-up',
        },
      ],
    },
    channel: {
      whatsappTitle: 'Approvals & alerts',
      whatsappMessage:
        'New booking request: @emma.k asked for tomorrow at 15:30. The slot is open on your calendar.',
      whatsappDetail: 'Approve or decline in one tap within the supported messaging window.',
      whatsappNote:
        'WhatsApp is for notifications and action buttons; free-text commands live on Telegram.',
      appTitle: 'Your business in one place',
      appItems: [
        'Inbox and conversations',
        'Content calendar and publications',
        'Appointments and customer list',
        'Installable on home screen (PWA) + Web Push',
      ],
      appNote:
        'Add it to your phone’s home screen and get instant notifications without Telegram or WhatsApp.',
    },
  },
}

const languagesByLocale: Record<
  Lang,
  { code: string; name: string; question: string; reply: string }[]
> = {
  tr: [
    { code: 'tr', name: 'Türkçe', question: 'Oda fiyatına kahvaltı dahil mi?', reply: 'Evet, kahvaltı dahil; 08:00–10:30 arası servis ediyoruz.' },
    {
      code: 'en',
      name: 'English',
      question: 'Is breakfast included in the room rate?',
      reply: 'Yes, breakfast is included and served from 08:00 to 10:30.',
    },
    {
      code: 'de',
      name: 'Deutsch',
      question: 'Ist das Frühstück im Zimmerpreis inbegriffen?',
      reply: 'Ja, das Frühstück ist inbegriffen und wird von 08:00 bis 10:30 Uhr serviert.',
    },
    {
      code: 'ru',
      name: 'Русский',
      question: 'Завтрак включён в стоимость номера?',
      reply: 'Да, завтрак включён, его подают с 08:00 до 10:30.',
    },
    { code: 'ar', name: 'العربية', question: 'هل الفطور مشمول في سعر الغرفة؟', reply: 'نعم، الفطور مشمول ويُقدَّم من الساعة 08:00 حتى 10:30.' },
  ],
  en: [
    { code: 'tr', name: 'Türkçe', question: 'Oda fiyatına kahvaltı dahil mi?', reply: 'Evet, kahvaltı dahil; 08:00–10:30 arası servis ediyoruz.' },
    {
      code: 'en',
      name: 'English',
      question: 'Is breakfast included in the room rate?',
      reply: 'Yes, breakfast is included and served from 08:00 to 10:30.',
    },
    {
      code: 'de',
      name: 'Deutsch',
      question: 'Ist das Frühstück im Zimmerpreis inbegriffen?',
      reply: 'Ja, das Frühstück ist inbegriffen und wird von 08:00 bis 10:30 Uhr serviert.',
    },
    {
      code: 'ru',
      name: 'Русский',
      question: 'Завтрак включён в стоимость номера?',
      reply: 'Да, завтрак включён, его подают с 08:00 до 10:30.',
    },
    { code: 'ar', name: 'العربية', question: 'هل الفطور مشمول في سعر الغرفة؟', reply: 'نعم، الفطور مشمول ويُقدَّم من الساعة 08:00 حتى 10:30.' },
  ],
}

export function JourneySection({ lang }: { lang: Lang }) {
  const t = storiesCopy[lang]
  const [selected, setSelected] = useState(0)
  const story = t.stories[selected]
  return (
    <section id="otomasyon" className="band-glow bg-band py-14 text-band-text md:py-20">
      <div className="gutter mx-auto max-w-[86rem]">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-[40rem]">
            <p className="text-sm font-semibold text-band-accent">{t.eyebrow}</p>
            <h2 className="type-title mt-2 text-white dark:text-primary">{t.title}</h2>
            <p className="mt-3 text-base leading-relaxed text-band-text/85 sm:text-lg">{t.body}</p>
          </div>
          <div role="group" aria-label={t.title} className="flex flex-wrap gap-2">
            {t.stories.map((s, i) => (
              <button
                key={s.tab}
                type="button"
                aria-pressed={selected === i}
                onClick={() => setSelected(i)}
                className="min-h-10 rounded-control border border-band-text/20 px-4 py-2 text-sm font-medium transition-colors hover:bg-band-text/10 aria-pressed:border-band-accent aria-pressed:bg-band-accent aria-pressed:text-on-band-accent"
              >
                {s.tab}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-6 rounded-frame border border-band-text/20 bg-canvas p-5 text-primary shadow-frame sm:p-6">
          <div key={selected} className="pop-in grid gap-5 lg:grid-cols-[1fr_1fr_1.1fr] lg:gap-7">
            <div>
              <p className="flex items-center gap-2 text-sm font-semibold text-secondary">
                <span className="grid size-6 place-items-center rounded-full bg-surface-subtle text-xs font-semibold text-primary">
                  1
                </span>
                <ChatIcon />
                {story.label}
              </p>
              <p className="mt-3 rounded-panel border border-border bg-surface p-3.5 text-base leading-relaxed font-medium">
                {story.question}
              </p>
            </div>
            <div>
              <p className="flex items-center gap-2 text-sm font-semibold text-action">
                <span className="grid size-6 place-items-center rounded-full bg-assistant text-xs font-semibold text-action">
                  2
                </span>
                <SettingsIcon />
                {t.working}
              </p>
              <p className="mt-3 text-sm leading-relaxed text-secondary sm:text-base">{story.work}</p>
            </div>
            <div className="rounded-panel border border-action/20 bg-assistant p-4">
              <p className="text-sm leading-relaxed font-medium text-primary sm:text-base">{story.reply}</p>
              <p className="mt-3 flex items-center gap-1.5 text-xs font-semibold text-action">
                <CheckIcon />
                {t.result}: <span className="text-primary">{story.result}</span>
              </p>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3.5 text-xs text-secondary">
            <span>{story.note}</span>
            <ExampleLabel>{t.example}</ExampleLabel>
          </div>
        </div>
      </div>
    </section>
  )
}

export function CapabilitiesSection({ lang }: { lang: Lang }) {
  const t = storiesCopy[lang].capabilities
  const [selected, setSelected] = useState(0)
  const languages = languagesByLocale[lang]
  const language = languages[selected]
  const icons = [
    <ImageIcon key="image" />,
    <UsersIcon key="users" />,
    <ChatIcon key="chat" />,
  ]
  return (
    <section id="yetenekler" className="border-y border-border bg-surface py-14 md:py-20">
      <div className="gutter mx-auto max-w-[86rem]">
        <SectionHeader eyebrow={t.eyebrow} title={t.title} body={t.body} />
        <div className="mt-8 grid gap-4 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)] lg:items-stretch">
          <article className="card-lift flex flex-col justify-between rounded-frame border border-border bg-assistant p-5 sm:p-6">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-heading text-xl font-semibold">{t.languageTitle}</h3>
                <ExampleLabel>{storiesCopy[lang].example}</ExampleLabel>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-secondary">{t.languageBody}</p>
              <div role="group" aria-label={t.languageTitle} className="mt-4 flex flex-wrap gap-1.5">
                {languages.map((l, i) => (
                  <button
                    key={l.code}
                    type="button"
                    lang={l.code}
                    aria-pressed={i === selected}
                    onClick={() => setSelected(i)}
                    className="min-h-9 rounded-control border border-border bg-surface px-3 text-xs font-medium transition-colors hover:border-control aria-pressed:border-action aria-pressed:bg-action aria-pressed:text-on-action"
                  >
                    {l.name}
                  </button>
                ))}
              </div>
            </div>
            <div
              key={language.code}
              lang={language.code}
              dir={language.code === 'ar' ? 'rtl' : 'ltr'}
              className="pop-in mt-5 space-y-2.5 text-sm leading-relaxed"
            >
              <p className="mr-6 rounded-2xl rounded-bl-sm border border-border bg-surface px-3.5 py-2.5">
                {language.question}
              </p>
              <p className="ml-6 rounded-2xl rounded-br-sm bg-action px-3.5 py-2.5 text-on-action">
                {language.reply}
              </p>
            </div>
          </article>
          <div className="grid divide-y divide-border overflow-hidden rounded-frame border border-border bg-canvas">
            {t.cards.map((card, i) => (
              <article key={card.title} className="flex items-start gap-3.5 p-4 sm:p-5">
                <span
                  aria-hidden
                  className="mt-0.5 grid size-9 shrink-0 place-items-center rounded-panel bg-assistant text-lg text-action"
                >
                  {icons[i]}
                </span>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                    <h3 className="font-heading text-base font-semibold">{card.title}</h3>
                    <span className="text-xs font-semibold text-action">{card.tag}</span>
                  </div>
                  <p className="mt-1 text-sm leading-relaxed text-secondary">{card.body}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}

export function ChannelPreview({
  lang,
  channel,
  owner,
}: {
  lang: Lang
  channel: number
  owner: Copy['owner']
}) {
  const t = storiesCopy[lang].channel
  return (
    <PhoneFrame label={owner.example} clock="21:00">
      <div className="flex min-h-[24rem] flex-col bg-canvas">
        <div className="flex items-center gap-3 border-b border-border bg-surface px-4 py-3">
          <Brand variant="monogram" size="sm" />
          <div>
            <p className="text-sm font-semibold">Pivoris</p>
            <p className="text-xs text-secondary">{owner.channels[channel].title}</p>
          </div>
        </div>
        {channel === 1 ? (
          <div className="dot-field flex flex-1 flex-col justify-center gap-3 p-4">
            <div className="rounded-2xl rounded-bl-sm border border-border bg-surface p-3.5">
              <p className="flex items-center gap-2 font-heading text-sm font-semibold">
                <CalendarIcon className="text-action" />
                {t.whatsappTitle}
              </p>
              <p className="mt-2 text-sm leading-relaxed">{t.whatsappMessage}</p>
              <p className="mt-2 text-xs leading-relaxed text-secondary">{t.whatsappDetail}</p>
              <p className="mt-2 text-right text-xs text-secondary">21:00</p>
            </div>
            <p className="rounded-panel bg-assistant p-3 text-xs leading-relaxed text-secondary">
              {t.whatsappNote}
            </p>
          </div>
        ) : (
          <div className="flex flex-1 flex-col p-4">
            <p className="font-heading text-lg font-semibold">{t.appTitle}</p>
            <ul className="mt-3 space-y-2">
              {t.appItems.map((item) => (
                <li
                  key={item}
                  className="flex items-center gap-2.5 rounded-panel border border-border bg-surface px-3.5 py-2.5 text-sm"
                >
                  <CheckIcon className="shrink-0 text-success" />
                  {item}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs leading-relaxed text-secondary">{t.appNote}</p>
          </div>
        )}
      </div>
    </PhoneFrame>
  )
}
