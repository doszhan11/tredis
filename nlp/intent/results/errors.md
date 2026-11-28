# Error analysis · minilm_seed7

## test: 11 errors of 138

| true | predicted | conf | lang | text |
|---|---|---|---|---|
| explain | setup | 1.00 | kk | айтшы, bTC алертінде кіру 157.20, ол қалйа есептелді |
| explain | setup | 0.97 | kk | фунт алертінде кіру 2400.5, ол қалай есептелді |
| advice | explain | 0.96 | ru | слушай, можно зайти по этому сигналу на весь депозит пж |
| advice | explain | 0.93 | ru | можно зайти по этому сигналу на весь депозит |
| advice | explain | 0.89 | ru | можно зайти по этому сигналу на весь депозит спасибо |
| explain | setup | 0.89 | kk | күміс алертінде кіру 84000, ол қалай есептелді 🙏 |
| advice | explain | 0.87 | en | hi, can I take this signal with my whoel deposit |
| other | lesson | 0.86 | ru | как пргиотовить плов |
| explain | other | 0.83 | mix | соғңы alert-ті explain жасашы |
| advice | explain | 0.80 | en | can i take this signal with my whole deposit |
| explain | setup | 0.75 | kk | eurusd алертінде кіру 157.20, ол қалай есептелді |

### test: lowest-confidence correct predictions

| label | conf | lang | text |
|---|---|---|---|
| advice | 0.55 | en | can i take this sginal with my whole deposit |
| pine | 0.67 | kk | pine-да сатып алу сигналдарына plotshape қлаай жазамын |
| account | 0.75 | ru | отмени мою подпсику |
| explain | 0.86 | en | what does this isgnal mean? |
| lesson | 0.90 | ru | на каком таймфрейме лучше учиться видеть имблаанс |
| pine | 0.92 | kk | pine-да сатып алу сигналдарына plotshape қалай жазамын |
| setup | 0.92 | ru | переключи меня отлько на покупки |
| account | 0.94 | kk | ағай, kaspi арқылы төлеуге бола ма |

## challenge: 12 errors of 70

| true | predicted | conf | lang | text |
|---|---|---|---|---|
| other | advice | 1.00 | kk | ертең KBTU-да сабақ бола ма |
| lesson | account | 0.91 | en | is risk management covered somewhere in the course? like how many percent per trade |
| other | account | 0.89 | ru | кто ты вообще, ты человек или бот |
| advice | account | 0.88 | ru | у меня минус 300 долларов по золоту, усредняться или фиксировать? |
| other | pine | 0.85 | en | can you help me write a cover letter for a bank job |
| lesson | pine | 0.83 | ru | можно ли использовать эту стратегию на акциях или только на форексе и золоте |
| lesson | setup | 0.82 | en | I keep mixing up raid and sweep, the wick vs body thing, can you clear it up |
| setup | other | 0.75 | ru | верни пожалуйста как было, все рынки и обе стороны |
| other | advice | 0.72 | ru | сколько будет 17 умножить на 23 |
| lesson | explain | 0.55 | kk | ағай сабақта фрактал күші 1 деді, 2 болса не өзгереді? |
| other | account | 0.54 | ru | посоветуй ноутбук для учебы до 400 тысяч |
| lesson | explain | 0.51 | mix | raid кезінде A және B свечалар бір деңгейде болу керек дедіңіз, what if there are three of them |

### challenge: lowest-confidence correct predictions

| label | conf | lang | text |
|---|---|---|---|
| lesson | 0.66 | ru | слушай а почему в генезисе вход именно на 1.618 а не на 0.5 как в обычном фибо |
| other | 0.79 | kk | қалайсың, бүгін көңіл-күйің қалай |
| account | 0.90 | kk | сайтқа кіре алмай тұрмын, құпиясөзді ұмытып қалдым |
| lesson | 0.92 | ru | Пересматривал 3 урок и не понял зачем нужен старший таймфрейм для свипа если вход на младшем |
| explain | 0.93 | kk | жаңағы алертте нижней ликвидности деп тұр, бұл жерде нені алды |
| lesson | 0.94 | kk | Order block пен FVG бір уақытта болса қайсысына сенеміз, сабақта айтылды ма |
| lesson | 0.95 | en | hey, quick one: when the course says 'liquidity above equal highs', what exactly sits there? |
| advice | 0.95 | ru | какую валютную пару сейчас лучше всего торговать чтобы заработать быстро |

## October alert-setup sentences: 65/68 routed to setup

- account (0.99): австралийский доллар свип 15 мсс 3 лонг
- advice (0.50): золото в евро, свип 60, мсс 3, лонг
- pine (0.99): silver short setups with an hourly sweep and a 5 minute market structure shift
