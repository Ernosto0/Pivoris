import { PRODUCT_NAME } from './brand'

export type Lang = 'tr' | 'en'

export type ChatMessage = {
  from: 'owner' | 'assistant'
  text: string
  time: string
  // A story graphic the owner sends, drawn from these three lines.
  attachment?: { kicker: string; title: string; note: string }
  // Inline buttons under an assistant message. Decisions are buttons, never typed text.
  actions?: string[]
}

// Mirrors the app's status vocabulary (frontend/src/components/StatusBadge.tsx).
export type PostStatus = 'published' | 'scheduled' | 'held' | 'pending'

type Titled = { title: string; body: string }
type Packaged = Titled & { badge?: string }

export type Copy = {
  meta: { title: string; description: string }
  nav: {
    links: { id: string; label: string }[]
    cta: string
    language: string
    toDark: string
    toLight: string
    skip: string
    menu: string
  }
  hero: {
    title: string
    accent: string
    lead: string
    cta: string
    secondary: string
    points: [string, string, string]
  }
  preview: {
    example: string
    screen: string
    greeting: string
    date: string
    waitingTitle: string
    queue: [string, string, string]
    queueCounts: [number, number, number]
    metricsTitle: string
    metrics: [string, string, string]
    metricValues: [number, number, number]
    customer: string
    time: string
    message: string
    reply: [string, string, string]
    facts: [string, string]
    source: string
    sent: string
    showSource: string
    hideSource: string
  }
  promises: Titled[]
  audience: { label: string; items: string[] }
  knowledge: {
    eyebrow: string
    title: string
    body: string
    pasteLabel: string
    pasteSample: string
    pasteNote: string
    ledgerTitle: string
    progress: string // "{n} / {total} doğrulandı"
    verified: string
    unverified: string
    verify: string
    reset: string
    usageNote: string
    facts: { category: string; label: string; value: string }[]
  }
  demo: {
    eyebrow: string
    title: string
    body: string
    points: Titled[]
    tabs: [string, string]
    example: string
    channel: string
    known: {
      customer: string
      time: string
      message: string
      draftLabel: string
      draft: [string, string, string]
      facts: { value: string; source: string }[]
      sent: string
      hint: string
    }
    unknown: {
      customer: string
      time: string
      message: string
      badge: string
      body: string
      questionLabel: string
      question: string
      afterAnswer: string
    }
  }
  owner: {
    eyebrow: string
    title: string
    body: string
    channels: Titled[]
    example: string
    bot: string
    botSub: string
    today: string
    placeholder: string
    chat: ChatMessage[]
    commandsTitle: string
    commandsHint: string
    commands: { ask: string; answer: string; action?: string }[]
  }
  content: {
    eyebrow: string
    title: string
    body: string
    note: string
    example: string
    heading: string
    heldReason: string
    posts: { day: string; time: string; kind: string; title: string; status: string; state: PostStatus }[]
  }
  trust: {
    eyebrow: string
    title: string
    items: [Titled, Titled, Titled, Titled]
  }
  // Compact local package (#paket): setup, billing/invoice, KVKK templates. Price comes from config.ts.
  localPackage: {
    eyebrow: string
    title: string
    items: [Packaged, Packaged, Packaged]
    legalLabel: string
    legal: { label: string; path: string }[]
    priceLabel: string
    cta: string
  }
  faq: { eyebrow: string; title: string; body: string; items: { q: string; a: string }[] }
  pilot: {
    eyebrow: string
    title: string
    body: string
    highlights: [string, string, string]
    nextStepsTitle: string
    nextSteps: Titled[]
    whatsappDirectLabel: string
    whatsappPrefill: string
  }
  form: {
    title: string
    subtitle: string
    categoryLabel: string
    categories: string[]
    business: string
    instagram: string
    instagramHint: string
    contact: string
    contactHint: string
    city: string
    consent: string
    submit: string
    sending: string
    required: string
    invalidEmail: string
    consentRequired: string
    sent: string
    preview: string
    failed: string
  }
  mobileCta: { label: string; sub: string }
  footer: {
    tagline: string
    trademark: string
    top: string
    privacy: string
    terms: string
    kvkk?: string
    siteNav: string
    legalNav: string
  }
}

export const copy: Record<Lang, Copy> = {
  tr: {
    meta: {
      title: `${PRODUCT_NAME} · Küçük işletmeler için Instagram asistanı`,
      description:
        'Pivoris rutin Instagram mesajlarını otomatik yanıtlar, yorumları özel sohbete taşır ve içeriklerinizi planlar. Telegram’dan yönetin, WhatsApp’tan gelişmeleri takip edin.',
    },
    nav: {
      links: [
        {
          id: 'yonetim',
          label: 'Sohbetten yönetim',
        },
        {
          id: 'yetenekler',
          label: 'Yetenekler',
        },
        {
          id: 'paket',
          label: 'Paket',
        },
        {
          id: 'sss',
          label: 'Sorular',
        },
      ],
      cta: 'Pilota başvurun',
      language: 'Dil',
      toDark: 'Koyu temaya geç',
      toLight: 'Açık temaya geç',
      skip: 'İçeriğe geç',
      menu: 'Menü',
    },
    hero: {
      title: 'Instagram hesabınız',
      accent: 'siz yokken de çalışsın',
      lead: 'Pivoris müşterilerinize doğrulanmış bilgilerle yanıt verir ve içeriğinizi hazırlar. Siz her şeyi Telegram’dan takip eder, gerektiğinde onay verirsiniz.',
      cta: 'Ücretsiz pilota başvurun',
      secondary: 'Simülasyonu deneyin',
      points: ['14 gün ücretsiz', 'Kart bilgisi yok', 'Kurulum 30 dakika'],
    },
    preview: {
      example: 'Örnek ekran',
      screen: 'Rutin iletişim',
      greeting: 'Günaydın, Ayşe',
      date: 'Salı, 10 Kasım',
      waitingTitle: 'Asistanınızın bugünü',
      queue: ['Otomatik yanıtlanan konuşma', 'Size iletilen konuşma', 'Sıradaki paylaşım'],
      queueCounts: [11, 2, 1],
      metricsTitle: 'Bugün',
      metrics: ['Gelen mesaj', 'Otomatik yanıt', 'Size iletilen'],
      metricValues: [14, 11, 2],
      customer: 'ayse.yilmaz',
      time: '23:47',
      message: 'Merhaba, aylık üyelik ne kadar?',
      reply: ['Merhaba! Aylık üyeliğimiz ', '. ', ''],
      facts: ['6.000 ₺', ''],
      source: 'Aylık üyelik · Doğrulanmış fiyat',
      sent: 'Otomatik yanıtlandı',
      showSource: 'Yanıtın kaynağını görün',
      hideSource: 'Kaynağı gizle',
    },
    promises: [
      {
        title: 'Rutin sorular kendiliğinden yanıtlansın.',
        body: 'Fiyat, saat, adres ve hizmet sorularını güncel işletme bilgilerinizle karşılasın. Her mesaj için telefonunuza uzanmayın.',
      },
      {
        title: 'İşletmenizi sohbetten yönetin.',
        body: 'Telegram’dan fotoğraf gönderin, içerik hazırlatın, günün özetini sorun. Bildirimler için WhatsApp’ı da seçebilirsiniz.',
      },
      {
        title: 'İlgi, konuşmada kaybolmasın.',
        body: 'Yorumdan özel mesaja, müsaitlikten randevuya uzanan akışları ve geri dönüş bekleyen müşterileri bir arada takip edin.',
      },
    ],
    audience: {
      label: 'Kimler için',
      items: [
        'Pilates ve spor stüdyoları',
        'Güzellik salonları',
        'Kafeler',
        'Butikler',
        'Klinikler',
        'Hizmet işletmeleri',
      ],
    },
    knowledge: {
      eyebrow: 'Bilgi kaynağı',
      title: 'Bir kez öğretin, her yanıtta güncel kalsın.',
      body: 'Web sitenizden, Instagram profilinizden veya fiyat mesajınızdan başlayın; doğruladığınız bilgiler tüm yanıtlara ve içeriklere kaynak olsun.',
      pasteLabel: 'Yapıştırdığınız metin',
      pasteSample:
        'Reformer Pilates Stüdyosu · Hafta içi 08:00–21:00 · Aylık üyelik (haftada 2 ders) 6.000 TL. İlk deneme dersimiz ücretsizdir. Adres: Bahçelievler Mah. No: 12',
      pasteNote: 'Ayıklama bir bilgiyi kendiliğinden doğrulamaz.',
      ledgerTitle: 'Bilgi kartlarınız',
      progress: '{n} / {total} doğrulandı',
      verified: 'Doğrulandı',
      unverified: 'Doğrulanmadı',
      verify: 'Doğrula',
      reset: 'Baştan göster',
      usageNote:
        'Güncellenen bilgi gelecekteki yanıtlara yansır; eski kaynağa bağlı içerikler incelemeye alınır.',
      facts: [
        { category: 'Fiyat', label: 'Aylık üyelik (haftada 2)', value: '6.000 ₺' },
        { category: 'Kampanya', label: 'İlk deneme dersi', value: 'Ücretsiz' },
        { category: 'Saatler', label: 'Hafta içi çalışma saatleri', value: '08:00 – 21:00' },
        { category: 'Adres', label: 'Stüdyo konumu', value: 'Bahçelievler Mah. No: 12' },
      ],
    },
    demo: {
      eyebrow: 'Otomatik müşteri iletişimi',
      title: 'Soru geldi. Yanıt gitti. Siz işinize devam ettiniz.',
      body: 'Rutin soruları doğruladığınız kayıtlarla doğrudan yanıtlar; bilmediği konuda tahmin yürütmez.',
      points: [
        {
          title: 'Rutin sorularda otomatik gönderim',
          body: 'Saat, adres, hizmet ve standart fiyat soruları kendi akışında yanıtlanır.',
        },
        {
          title: 'Kaynağı izlenebilir yanıtlar',
          body: 'Her değerin hangi bilgi kartından geldiği ve ne zaman doğrulandığı bellidir.',
        },
        {
          title: 'Bilinmeyende durur ve size sorar',
          body: 'Eksik bilgi veya özel talepte tahmin etmez; cevabınızı kaydedip bir dahaki sefere kullanır.',
        },
      ],
      tabs: ['Otomatik yanıt', 'Size ihtiyaç var'],
      example: 'Örnek ekran',
      channel: 'Instagram DM',
      known: {
        customer: 'ayse.yilmaz',
        time: '23:47',
        message: 'Merhaba, aylık üyelik ne kadar?',
        draftLabel: 'Pivoris yanıtladı',
        draft: ['Merhaba! Aylık üyeliğimiz ', '. ', ''],
        facts: [
          {
            value: '6.000 ₺',
            source: 'Aylık üyelik · Fiyat · 12 Ekim’de doğrulandı',
          },
        ],
        sent: 'Otomatik gönderildi · 23:47',
        hint: 'Kaynağı görmek için fiyata dokunun.',
      },
      unknown: {
        customer: 'elif.k',
        time: '21:12',
        message: 'Hamile pilatesi dersiniz var mı?',
        badge: 'Size iletildi',
        body: 'Bu konuda doğrulanmış bir bilgi yok. Asistan tahmin etmek yerine durdu ve size sordu.',
        questionLabel: 'Asistanın size sorusu',
        question: '“Hamile pilatesi dersi” hakkında kayıtlı bilgi yok. Müşteriye ne söyleyelim?',
        afterAnswer: 'Cevabınızı bilgi olarak eklerseniz, bir dahaki benzer soruda onu kullanır.',
      },
    },
    owner: {
      eyebrow: 'Sohbetten yönetim',
      title: 'İşletmenize bir mesaj kadar yakın.',
      body: 'Telegram’dan talimat ve fotoğraf gönderin; bildirim ve onayları uygulama, Telegram veya WhatsApp’tan takip edin.',
      channels: [
        {
          title: 'Telegram',
          body: 'Serbest metin komutlar, fotoğraftan içerik hazırlama, asistana görev verme ve günlük özetler.',
        },
        {
          title: 'WhatsApp',
          body: 'Önemli bildirimler, özetler ve desteklenen mesajlaşma süresinde onay/ret butonları.',
        },
        {
          title: 'Web uygulaması (PWA)',
          body: 'Gelen kutusu, içerik takvimi, müşteri listeleri ve ana ekranda Web Push bildirimleri.',
        },
      ],
      example: 'Örnek sohbet',
      bot: PRODUCT_NAME,
      botSub: 'Telegram · İşletme asistanınız',
      today: 'Bugün',
      placeholder: 'Mesaj yazın',
      chat: [
        {
          from: 'owner',
          time: '09:12',
          attachment: {
            kicker: 'Yoga Atölyesi',
            title: 'Gün batımı yogası',
            note: 'Cumartesi 19:00',
          },
          text: 'Bu fotoğrafla cumartesi etkinliği için bir story hazırla.',
        },
        {
          from: 'assistant',
          time: '09:12',
          text: 'Fotoğrafı aldım. Etkinlik bilgilerinizle bir Story taslağı hazırlıyorum.',
        },
        {
          from: 'owner',
          time: '09:14',
          text: 'Bugün kaç DM geldi?',
        },
        {
          from: 'assistant',
          time: '09:14',
          text: '14 mesaj geldi. 11 konuşma otomatik yanıtlandı; 2 konuşma size iletildi, 1 mesaj yanıt bekliyor.',
        },
      ],
      commandsTitle: 'Telegram’dan neler isteyebilirsiniz?',
      commandsHint: 'Sohbette görmek için dokunun',
      commands: [
        {
          ask: 'Cumartesi etkinliği için bir story hazırla.',
          answer:
            'İşletme bilgilerinizden bir Story taslağı hazırlıyorum. İçerik ekranında inceleyebilirsiniz.',
        },
        {
          ask: 'Yanıtlar biraz daha samimi olsun.',
          answer: 'Yanıt tonunu daha samimi yapayım mı? Sonraki taslaklarda geçerli olur.',
          action: 'Evet, güncelle',
        },
        {
          ask: 'Yarınki paylaşımı cuma 19:00’a al.',
          answer: 'İlgili paylaşımın yeni zamanı Cuma 19:00 olacak. Değişikliği uygulayayım mı?',
          action: 'Saati değiştir',
        },
        {
          ask: 'Son 7 günde Instagram’da durum nasıl?',
          answer: 'Son 7 günün erişim, görüntülenme ve etkileşim verilerini bağlı hesabınızdan getiriyorum.',
        },
      ],
    },
    content: {
      eyebrow: 'Paylaşımlar',
      title: 'Fikirden yayın takvimine, aynı yerde.',
      body: 'Gönderi, Story, carousel ve Reels içeriklerinizi planlayın; doğrulanmış fiyatlarınızdan markalı fiyat kartları oluşturun.',
      note: 'Planlanan paylaşım, Instagram yayınlandığını doğrulayana kadar “yayınlandı” sayılmaz; hata olursa nedenini bildirir.',
      example: 'Örnek',
      heading: 'Bu hafta',
      heldReason: 'Cumartesi açılış saati değiştiği için kendiliğinden beklemeye alındı.',
      posts: [
        {
          day: 'Pzt',
          time: '19:00',
          kind: 'Story · Fiyat kartı',
          title: 'Gün batımı yogası',
          status: 'Yayınlandı',
          state: 'published',
        },
        {
          day: 'Çar',
          time: '12:30',
          kind: 'Reels',
          title: 'Stüdyoda bir gün',
          status: 'Planlandı',
          state: 'scheduled',
        },
        {
          day: 'Cum',
          time: '19:00',
          kind: 'Carousel',
          title: 'Hafta sonu ders programı',
          status: 'Beklemede',
          state: 'held',
        },
        {
          day: 'Paz',
          time: '10:00',
          kind: 'Gönderi',
          title: 'Yeni başlayanlar atölyesi',
          status: 'Taslak hazır',
          state: 'pending',
        },
      ],
    },
    trust: {
      eyebrow: 'Kontrol ve güvenlik',
      title: 'Kontrol sizde, verileriniz güvende.',
      items: [
        {
          title: 'İşlem bazlı yetki',
          body: 'Her işlemi otomatik, bana sor veya kapalı yapın; siz yazarken asistan bekler.',
        },
        {
          title: 'Tek kullanımlık onay',
          body: 'Onay tek işleme ve son metne bağlıdır; içerik değişirse düşer.',
        },
        {
          title: 'Ekip ve ayrı alan',
          body: 'Sahip, yönetici ve personel rolleriyle çalışın; her işletmenin verisi ayrı tutulur.',
        },
        {
          title: 'Şifresiz giriş ve silme',
          body: 'Resmi Instagram girişiyle şifresiz bağlanır; bağlantıyı kestiğinizde veriler silinir.',
        },
      ],
    },
    localPackage: {
      eyebrow: 'Yerel paket',
      title: 'Yazılımın yanında hazır gelenler.',
      items: [
        {
          title: 'Birlikte kurulum',
          body: 'Yaklaşık 30 dakikada birlikte kurarız: Burdur–Antalya’da yerinde, diğer şehirlerde görüntülü.',
        },
        {
          title: 'Sabit ₺ abonelik ve fatura',
          body: 'Deneme sonrası Türkiye’de sabit ₺ (+ KDV), yurt dışında $ (+ vergi); fatura Dodo Payments’tan.',
        },
        {
          title: 'KVKK şablonları',
          badge: 'Taslak',
          body: 'Kurulumda aydınlatma metni ve veri işleme taslaklarını veririz; yayınlamadan önce avukatınıza onaylatın.',
        },
      ],
      legalLabel: 'Yasal belgeler',
      legal: [
        { label: 'Gizlilik politikası', path: '/privacy' },
        { label: 'Kullanım koşulları', path: '/terms' },
        { label: 'KVKK aydınlatma metni', path: '/kvkk' },
        { label: 'Veri silme', path: '/data-deletion' },
      ],
      priceLabel: 'Paket fiyatı',
      cta: 'Pilota başvurun',
    },
    faq: {
      eyebrow: 'Sorular',
      title: 'Sık sorulanlar',
      body: 'Başka bir sorunuz varsa pilot formundan yazabilirsiniz.',
      items: [
        {
          q: 'Her mesajı tek tek onaylamam gerekiyor mu?',
          a: 'Hayır. Dilerseniz onayla başlayabilirsiniz; uygun bir konuda 20’den fazla yanıtı değiştirmeden onayladığınızda Pivoris otomatiğe almayı önerir. Özel teklifler, takvim işlemleri, sesli mesaj yanıtları ve fotoğraflar her zaman onayınıza sunulur.',
        },
        {
          q: 'Gönderi yorumlarıyla da ilgileniyor mu?',
          a: 'Evet. İzinler uygunsa rutin yorumları yanıtlar ve fiyat sorularını herkese açık yazmak yerine özel mesaja taşır.',
        },
        {
          q: 'Randevu ve takip mesajları nasıl çalışıyor?',
          a: 'Bağlı takvimde müsaitlik kontrol edilir; randevu oluşturma, değiştirme ve iptal talepleri kararınızla işlenir. Uygun konuşmalarda tek seferlik takip taslağı hazırlanır.',
        },
        {
          q: 'Asistanı müşteriye açmadan deneyebilir miyim?',
          a: 'Evet. Uygulamadaki test sohbetinde gerçek müşteriye mesaj göndermeden kendi bilgilerinizle asistanı deneyebilirsiniz.',
        },
        {
          q: 'Pilot bitince ne olacak?',
          a: '14 günlük deneme ücretsizdir ve kendiliğinden ücretlendirme olmaz. Devam etmek isterseniz Dodo Payments güvencesiyle kartla abone olabilirsiniz; pilot işletmelere özel kurucu paketi sunulur.',
        },
      ],
    },
    pilot: {
      eyebrow: 'Pilot programı',
      title: 'İşletmenize daha çok zaman ayırın.',
      body: 'Instagram’ı aktif kullanan 10–15 yerel işletmeyle başlıyoruz; gerçek iş akışınızda 14 gün ücretsiz deneyin.',
      highlights: ['14 gün ücretsiz · kart yok', '30 dk birlikte kurulum', 'Kurucu ekiple birebir destek'],
      nextStepsTitle: 'Başvurudan sonra',
      nextSteps: [
        { title: '24 saat içinde', body: 'E-postayla ulaşıp kısa bir görüşme planlarız.' },
        { title: 'Kurulumda', body: '30 dakikada bilgileri girip birlikte deneriz.' },
        { title: 'Sonrasında', body: 'Rutin sorular yanıtlanır, özetler telefonunuza gelir.' },
      ],
      whatsappDirectLabel: 'Form doldurmak istemiyor musunuz? Bize WhatsApp’tan yazın',
      whatsappPrefill: `Merhaba, ${PRODUCT_NAME} pilot programı hakkında bilgi almak istiyorum.`,
    },
    form: {
      title: 'Pilot başvurusu',
      subtitle: 'Yaklaşık 1 dakika sürer.',
      categoryLabel: 'İşletme türü',
      categories: [
        'Güzellik / Bakım',
        'Kafe / Restoran',
        'Mağaza / Butik',
        'Spor / Pilates',
        'Klinik / Sağlık',
        'Hizmet işletmesi',
        'Diğer',
      ],
      business: 'İşletme adı',
      instagram: 'Instagram hesabı',
      instagramHint: '@kullaniciadi',
      contact: 'E-posta',
      contactHint: 'Size buradan ulaşacağız',
      city: 'Şehir',
      consent:
        'Bilgilerimin yalnızca pilot programı hakkında benimle iletişime geçmek için kullanılmasını kabul ediyorum. Bilgilerim başkasıyla paylaşılmaz ve istediğimde silinir.',
      submit: 'Başvuruyu gönder',
      sending: 'Gönderiliyor…',
      required: 'Bu alan gerekli.',
      invalidEmail: 'Geçerli bir e-posta adresi girin.',
      consentRequired: 'Devam etmek için onay kutusunu işaretleyin.',
      sent: 'Teşekkürler, başvurunuz alındı. 24 saat içinde size ulaşacağız.',
      preview: 'Önizleme: bu form henüz bir yere bağlı değil. Bilgileriniz gönderilmedi.',
      failed: 'Gönderilemedi. Bağlantınızı kontrol edip tekrar deneyin.',
    },
    mobileCta: { label: 'Ücretsiz pilota başvurun', sub: '14 gün · kart yok' },
    footer: {
      tagline: 'İşletmenizi bilen, rutin işleri halleden asistanınız.',
      trademark:
        'Instagram ve WhatsApp, Meta Platforms, Inc.’in ticari markalarıdır; Telegram, sahibinin ticari markasıdır. Bu ürün bu şirketlerle bağlantılı değildir.',
      top: 'Başa dön',
      privacy: 'Gizlilik Politikası',
      terms: 'Kullanım Koşulları',
      kvkk: 'KVKK Aydınlatma Metni',
      siteNav: 'Sayfa bölümleri',
      legalNav: 'Yasal belgeler',
    },
  },
  en: {
    meta: {
      title: `${PRODUCT_NAME} · An Instagram assistant for small businesses`,
      description:
        'Pivoris automatically answers routine Instagram questions, moves comments into private conversations and plans content. Manage tasks on Telegram and follow updates on WhatsApp.',
    },
    nav: {
      links: [
        {
          id: 'yonetim',
          label: 'Chat control',
        },
        {
          id: 'yetenekler',
          label: 'Capabilities',
        },
        {
          id: 'paket',
          label: 'Package',
        },
        {
          id: 'sss',
          label: 'Questions',
        },
      ],
      cta: 'Apply for the pilot',
      language: 'Language',
      toDark: 'Switch to dark theme',
      toLight: 'Switch to light theme',
      skip: 'Skip to content',
      menu: 'Menu',
    },
    hero: {
      title: 'Your Instagram keeps working',
      accent: 'while you’re away',
      lead: 'Pivoris answers your customers from verified details and prepares your content. You follow everything on Telegram and approve when it matters.',
      cta: 'Apply for the free pilot',
      secondary: 'Try the simulation',
      points: ['Free for 14 days', 'No card needed', '30-minute setup'],
    },
    preview: {
      example: 'Example screen',
      screen: 'Routine conversations',
      greeting: 'Good morning, Anna',
      date: 'Tuesday, 10 November',
      waitingTitle: 'Your assistant’s day',
      queue: ['Conversations answered automatically', 'Conversations passed to you', 'Upcoming post'],
      queueCounts: [11, 2, 1],
      metricsTitle: 'Today',
      metrics: ['Messages received', 'Automatic replies', 'Passed to you'],
      metricValues: [14, 11, 2],
      customer: 'anna.berg',
      time: '23:47',
      message: 'Hi, how much is a monthly membership?',
      reply: ['Hi! A monthly membership is ', '. ', ''],
      facts: ['$180', ''],
      source: 'Monthly membership · Verified price',
      sent: 'Answered automatically',
      showSource: 'See the reply’s source',
      hideSource: 'Hide source',
    },
    promises: [
      {
        title: 'Let recurring questions answer themselves.',
        body: 'Prices, hours, your address and services, answered with current business details. No need to reach for your phone every time.',
      },
      {
        title: 'Run your business through chat.',
        body: 'Send a photo on Telegram, ask for content or check today’s summary. Choose WhatsApp for notifications too.',
      },
      {
        title: 'Keep customer interest moving.',
        body: 'Follow the journey from comment to private chat and availability to appointment. See the customers who still need a follow-up.',
      },
    ],
    audience: {
      label: 'Made for',
      items: [
        'Pilates and fitness studios',
        'Beauty salons',
        'Cafés',
        'Boutiques',
        'Clinics',
        'Service businesses',
      ],
    },
    knowledge: {
      eyebrow: 'Source of truth',
      title: 'Teach it once. Keep every reply current.',
      body: 'Start from your website, Instagram profile or a pasted price message; verified details power both replies and content.',
      pasteLabel: 'The text you paste',
      pasteSample:
        'Reformer Pilates Studio · Weekdays 08:00–21:00 · Monthly membership (2x/week) $180. Your first trial class is free. Address: Bahçelievler Mah. No: 12',
      pasteNote: 'Picking out a fact never verifies it.',
      ledgerTitle: 'Your fact cards',
      progress: '{n} of {total} verified',
      verified: 'Verified',
      unverified: 'Not verified',
      verify: 'Verify',
      reset: 'Show again',
      usageNote:
        'Updated facts carry into future replies; content that depends on the old version is flagged for review.',
      facts: [
        { category: 'Price', label: 'Monthly membership (2x/week)', value: '$180' },
        { category: 'Offer', label: 'First trial class', value: 'Free' },
        { category: 'Hours', label: 'Weekday opening hours', value: '08:00 – 21:00' },
        { category: 'Address', label: 'Studio location', value: 'Bahçelievler Mah. No: 12' },
      ],
    },
    demo: {
      eyebrow: 'Automatic customer conversations',
      title: 'Question received. Reply sent. Your day continues.',
      body: 'Answers routine enquiries directly from verified records, and never guesses when details are missing.',
      points: [
        {
          title: 'Automatic replies to routine questions',
          body: 'Hours, location, services and standard pricing enquiries are answered automatically.',
        },
        {
          title: 'Traceable business facts',
          body: 'Every value shows which fact card it came from and when it was verified.',
        },
        {
          title: 'Stops and asks when unsure',
          body: 'Missing info or a special request? It asks you, and learns your answer for next time.',
        },
      ],
      tabs: ['Automatic reply', 'Needs your input'],
      example: 'Example screen',
      channel: 'Instagram DM',
      known: {
        customer: 'anna.berg',
        time: '23:47',
        message: 'Hi, how much is a monthly membership?',
        draftLabel: 'Pivoris replied',
        draft: ['Hi! A monthly membership is ', '. ', ''],
        facts: [
          {
            value: '$180',
            source: 'Monthly membership · Price · verified 12 Oct',
          },
        ],
        sent: 'Sent automatically · 23:47',
        hint: 'Tap the price to see its source.',
      },
      unknown: {
        customer: 'emma.k',
        time: '21:12',
        message: 'Do you offer prenatal Pilates?',
        badge: 'Passed to you',
        body: 'There is no verified fact about this. Instead of guessing, the assistant stopped and asked you.',
        questionLabel: 'The assistant asks you',
        question: 'Nothing is on record about “prenatal Pilates”. What should we tell the customer?',
        afterAnswer: 'If you save your answer as a fact, it is used the next time someone asks.',
      },
    },
    owner: {
      eyebrow: 'Manage through chat',
      title: 'Your business, a message away.',
      body: 'Send instructions and photos on Telegram; follow notifications and approvals in the app, Telegram or WhatsApp.',
      channels: [
        {
          title: 'Telegram',
          body: 'Free-text commands, photo-to-content, assistant tasks and daily summaries.',
        },
        {
          title: 'WhatsApp',
          body: 'Important alerts, summaries and approve/reject buttons within the messaging window.',
        },
        {
          title: 'Web app (PWA)',
          body: 'Inbox, content calendar, customer lists and home-screen Web Push notifications.',
        },
      ],
      example: 'Example chat',
      bot: PRODUCT_NAME,
      botSub: 'Telegram · Your business assistant',
      today: 'Today',
      placeholder: 'Message',
      chat: [
        {
          from: 'owner',
          time: '09:12',
          attachment: {
            kicker: 'Yoga Studio',
            title: 'Sunset yoga',
            note: 'Saturday 19:00',
          },
          text: 'Prepare a story for Saturday’s event with this photo.',
        },
        {
          from: 'assistant',
          time: '09:12',
          text: 'Photo received. I’m preparing a Story draft using your event details.',
        },
        {
          from: 'owner',
          time: '09:14',
          text: 'How many DMs came in today?',
        },
        {
          from: 'assistant',
          time: '09:14',
          text: '14 messages received. 11 conversations answered automatically, 2 passed to you and 1 message awaiting a reply.',
        },
      ],
      commandsTitle: 'What can you ask on Telegram?',
      commandsHint: 'Tap to preview',
      commands: [
        {
          ask: 'Prepare a story for Saturday’s event.',
          answer: 'I’m preparing a Story draft using your business details. You can review it in Content.',
        },
        {
          ask: 'Make the replies a little warmer.',
          answer: 'Shall I make the voice warmer for future drafts?',
          action: 'Update voice',
        },
        {
          ask: 'Move tomorrow’s post to Friday at 19:00.',
          answer: 'The post will move to Friday at 19:00. Apply the change?',
          action: 'Change time',
        },
        {
          ask: 'How did Instagram do over the last 7 days?',
          answer:
            'I’m retrieving reach, views and interactions for the last 7 days from your connected account.',
        },
      ],
    },
    content: {
      eyebrow: 'Posts',
      title: 'From idea to publishing calendar.',
      body: 'Plan feed posts, Stories, carousels and Reels, and generate branded price cards from verified facts.',
      note: 'A scheduled post is only counted as published once Instagram confirms it went live; if it fails, you hear why.',
      example: 'Example',
      heading: 'This week',
      heldReason: 'Put on hold automatically because Saturday opening time changed.',
      posts: [
        {
          day: 'Mon',
          time: '19:00',
          kind: 'Story · Price card',
          title: 'Sunset yoga',
          status: 'Published',
          state: 'published',
        },
        {
          day: 'Wed',
          time: '12:30',
          kind: 'Reels',
          title: 'A day at the studio',
          status: 'Scheduled',
          state: 'scheduled',
        },
        {
          day: 'Fri',
          time: '19:00',
          kind: 'Carousel',
          title: 'Weekend class schedule',
          status: 'On hold',
          state: 'held',
        },
        {
          day: 'Sun',
          time: '10:00',
          kind: 'Feed post',
          title: 'Beginners’ workshop',
          status: 'Draft ready',
          state: 'pending',
        },
      ],
    },
    trust: {
      eyebrow: 'Control and security',
      title: 'You stay in control, and your data stays yours.',
      items: [
        {
          title: 'Per-action control',
          body: 'Set each action to automatic, ask me or off; while you reply, the assistant pauses.',
        },
        {
          title: 'Single-use approvals',
          body: 'Each approval binds to one action and its final text—if edited, it expires.',
        },
        {
          title: 'Team roles & isolation',
          body: 'Share work across owner, manager and staff roles with isolated business data.',
        },
        {
          title: 'Official login & deletion',
          body: 'Connects via official Instagram login without your password; disconnecting deletes data.',
        },
      ],
    },
    localPackage: {
      eyebrow: 'Local package',
      title: 'Included alongside the software.',
      items: [
        {
          title: 'Assisted setup',
          body: 'Set up together in ~30 minutes—in person around Burdur–Antalya, or by video elsewhere.',
        },
        {
          title: 'Fixed ₺ billing & invoices',
          body: 'After the trial, pay in fixed ₺ (+ VAT) in Türkiye or $ (+ tax) elsewhere via Dodo Payments.',
        },
        {
          title: 'KVKK templates',
          badge: 'Draft',
          body: 'Includes draft customer-notice and data-processing templates; review with counsel before publishing.',
        },
      ],
      legalLabel: 'Legal documents',
      legal: [
        { label: 'Privacy policy', path: '/privacy' },
        { label: 'Terms of use', path: '/terms' },
        { label: 'Data deletion', path: '/data-deletion' },
      ],
      priceLabel: 'Package price',
      cta: 'Apply for the pilot',
    },
    faq: {
      eyebrow: 'Questions',
      title: 'Frequently asked',
      body: 'Anything else? Add a note in the pilot form.',
      items: [
        {
          q: 'Do I need to approve every message?',
          a: 'No. Start with approval if you like—after 20+ clean approvals on an eligible topic, Pivoris suggests making it automatic. Custom offers, calendar changes, voice-note replies and photos always ask you.',
        },
        {
          q: 'Does it handle post comments too?',
          a: 'Yes. With the required permissions, it answers routine comments and moves pricing questions into private replies rather than posting prices publicly.',
        },
        {
          q: 'How do bookings and follow-ups work?',
          a: 'Checks availability on a connected calendar and prepares booking, reschedule or cancellation requests for your decision. Optional follow-ups prepare a single draft.',
        },
        {
          q: 'Can I try the assistant before using it with customers?',
          a: 'Yes. The built-in test chat lets you try real questions with your business details without messaging customers.',
        },
        {
          q: 'What happens after the pilot?',
          a: 'The 14-day trial is free with no automatic charges. Subscribe by card via Dodo Payments whenever ready, with a dedicated monthly founder plan for pilot businesses.',
        },
      ],
    },
    pilot: {
      eyebrow: 'Pilot programme',
      title: 'Make more time for your business.',
      body: 'Starting with 10–15 local businesses active on Instagram—try it in your real workflow, free for 14 days.',
      highlights: ['Free for 14 days · no card', '30-minute assisted setup', 'Direct founder support'],
      nextStepsTitle: 'After you apply',
      nextSteps: [
        { title: 'Within 24 hours', body: 'We email you to schedule a short call.' },
        { title: 'At setup', body: 'We enter your details and test together in 30 minutes.' },
        { title: 'From then on', body: 'Routine questions get answered; summaries come to you.' },
      ],
      whatsappDirectLabel: 'Prefer not to fill in a form? Message us on WhatsApp',
      whatsappPrefill: `Hi, I would like to learn more about the ${PRODUCT_NAME} pilot programme.`,
    },
    form: {
      title: 'Pilot application',
      subtitle: 'Takes about a minute.',
      categoryLabel: 'Business type',
      categories: [
        'Beauty / Salon',
        'Café / Restaurant',
        'Shop / Retail',
        'Fitness / Pilates',
        'Clinic / Health',
        'Services',
        'Other',
      ],
      business: 'Business name',
      instagram: 'Instagram account',
      instagramHint: '@username',
      contact: 'Email',
      contactHint: 'This is how we will reach you',
      city: 'City',
      consent:
        'I agree that my details are used only to contact me about the pilot programme. They are not shared with anyone and are deleted when I ask.',
      submit: 'Send application',
      sending: 'Sending…',
      required: 'This field is required.',
      invalidEmail: 'Enter a valid email address.',
      consentRequired: 'Tick the consent box to continue.',
      sent: 'Thank you, we received your application. We will be in touch within 24 hours.',
      preview: 'Preview: this form is not connected yet. Nothing was sent.',
      failed: 'Could not send. Check your connection and try again.',
    },
    mobileCta: { label: 'Apply for the free pilot', sub: '14 days · no card' },
    footer: {
      tagline: 'An assistant that knows your business and handles the routine.',
      trademark:
        'Instagram and WhatsApp are trademarks of Meta Platforms, Inc.; Telegram is a trademark of its owner. This product is not affiliated with these companies.',
      top: 'Back to top',
      privacy: 'Privacy Policy',
      terms: 'Terms of Use',
      siteNav: 'Page sections',
      legalNav: 'Legal documents',
    },
  },
}
