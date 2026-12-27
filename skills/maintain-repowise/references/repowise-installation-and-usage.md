# RepoWise 0.65: patched-установка и рабочие рецепты

## Область и источник истины

Цель — patched 0.65.0 поверх upstream v0.65.0, не описание текущей установки конкретного пользователя. Release pin: `dab45b454de7a631ab2eb2f83b2b1fd96ec68663`. Это проверенный CLI code-коммит; main может содержать отдельно проверенные изменения skill/helper/инструкции без изменения установленного CLI. Не подставлять изменяемый main. Проверки пакета не доказывают исправность живых индексов. Исторические результаты 0.48/0.55 сюда не переносятся как текущий PASS.

Опции сверены с рабочим CLI 0.65.0: init, update, generate, restyle, reindex, doctor, workspace add. Перед выполнением проверить фактически выбранный runtime и его help. Полные готовые рецепты, accounting-скрипт и SQLite contamination audit находятся в основном SKILL.md; эта справка объясняет установку и выбор маршрута.

Skill остаётся explicit-only. Разрешение исследовать состояние не разрешает устанавливать tool, открывать старую базу новой версией, регистрировать MCP, менять hooks, запускать reindex или LLM generation. Каждую мутацию выполнять только в согласованном объёме. Не включать автоматизацию вслед за version warning.

Все пути /path/to/... и параметры в угловых скобках — placeholders: разрешить их до исполнения. Provider/model/reasoning/style/concurrency брать из выбранного repo или явного решения пользователя. Ни Codex, ни большая модель, ни Ollama не являются обязательными defaults.

## Содержание

1. Inspection и выбор режима
2. Установка и upgrade CLI
   - 2A. Восстановление checkout и обновление самого форка
3. Независимый init и embedder
4. Git exclude и editor/hook policy
5. Плагин Codex, прямой MCP и workspace
6. Worktree и переписанная история
7. Update и model-written prose
8. Acceptance, accounting и contamination
9. Vector repair и безопасное продолжение

## 1. Inspection прежде установки

В каждом явно включённом в задачу repo определить canonical root, HEAD, WIP, существующие .repowise/state.json, config.yaml, wiki.db, vectors/manifest.json, остаток lancedb и пользовательские editor files. Не исследовать произвольные соседние каталоги.

Общий preservation/identity gate основного skill обязателен и для обычного update/generate, и для preview, не только при установке. До CLI-доступа к существующему индексу сверить canonical root с `repositories.local_path` и ID в фактически настроенной базе через native read-only SQLite; пример для default repo-local базы находится в skill. В 0.65 поиск по пути при точном промахе может перепривязать единственную подходящую запись локального хранилища и переименовать страницы репозитория. При несовпадении пути остановиться до обращения через CLI/MCP, согласовать восстановление и проверить ID. Не править SQL, не создавать второй repo и не переинициализировать индекс автоматически.

Git status должен охватывать исходники и untracked файлы, а не только AGENTS/editor settings. Классифицировать WIP по реальному parser scope и зафиксировать согласованный snapshot до/после. Обычный update/generate тоже читает живые dirty-файлы: отсутствие `--working-tree` не выбирает committed blobs. Если нужны строго закоммиченные данные и parser может увидеть WIP, остановиться для решения пользователя; не применять stash/reset/checkout/copy. Доказанно исключённые runtime-папки сами по себе не препятствуют обслуживанию.

До update/preview установить допустимую область записи. Готовые update-команды skill используют `REPOWISE_SKIP_EDITOR_SETUP=1` и `--no-agents` для сохранения editor files; намеренное обновление managed-файлов — отдельный выбор пользователя. В текущем pin отдельный coverage-hook sync этим editor opt-out не подавляется: он может изменить `.claude/settings.local.json`. Проверить `hooks.coverage_reingest` и существующие RepoWise coverage re-ingest entries. Если разрешены только `.repowise/**` и отсутствие изменения hook-файла не установлено, не запускать update/preview; не отключать/удалять настройки, чтобы обойти ограничение. Проверять файлы по исходной baseline после разрешённого запуска.

```bash
cd /path/to/repository
git rev-parse --show-toplevel
git branch --show-current
git rev-parse HEAD
git status --short
repowise --version
repowise telemetry status
codex mcp list
command -v ollama >/dev/null 2>&1 && ollama list
```

Показывать только имена/наличие API-key variables, не значения. Из .env читать только нужные несекретные selectors/model. Наличие Ollama-модели не выбирает её автоматически.

Если текущий runtime уже совместимо обслуживает существующий индекс, проверить status и полный doctor. При здоровом индексе повторный init не нужен. Частичная .repowise может быть resumable init или пользовательским scaffold; её нельзя удалять по имени каталога. Schema error после upgrade диагностировать, а не маскировать init --force.

До первого открытия существующего индекса новым runtime применить действующую preservation/backup policy: даже status, doctor, preview или запуск MCP могут применить additive schema migrations. Не запрашивать повторное разрешение только потому, что изменился code pin уже установленного/выбранного runtime: его использование входит в порученное обслуживание индекса. Сохранность данных, identity и write-boundary gates остаются обязательными; дополнительные копии или восстановление данных не разрешаются автоматически. SQLite mode=ro audit не требует запуска нового CLI. Не создавать копии checkout/workspace без отдельного разрешения.

Сначала определить single-repo или workspace:

- один repo без утверждённого workspace — намеренный --no-workspace;
- все зарегистрированные repos — --workspace;
- один alias workspace — --repo <ALIAS>;
- несколько прикреплённых к ChatGPT/Codex папок не создают RepoWise workspace;
- generate выполняется для конкретного repo, не всего workspace.

## 2. Установка и upgrade CLI

Только после явной просьбы пользователя, проверки pin, действующих MCP и preservation policy:

Если обслуживание требует эксклюзивного доступа — в том числе перед открытием существующего store новым runtime — агент сам временно отключает связанные RepoWise MCP и после проверки возвращает их. Сам запрос пользователя на обслуживание/настройку включает это разрешение; отдельно согласовывать паузу поиска, ждать готовности пользователя или координировать других агентов не нужно. Кратко сообщить о временной недоступности и действовать по разделу «Temporary MCP isolation during approved maintenance» основного skill.

Определить все существующие MCP-маршруты к затронутым индексам, включая другие workspace с теми же индексами; сохранить точные registrations/enabled state. Временно отключить доступ и автоматическое возрождение, затем остановить только подтверждённые RepoWise MCP-процессы. Если риск параллельного доступа нельзя быстро исключить, выбрать изоляцию вместо долгого исследования совместимости старых процессов. Весь затронутый shared workspace на это время может потерять поиск по всем aliases. Старые процессы не просто замораживать с последующим возвратом: после обслуживания запускать текущий совместимый runtime. Посторонние процессы/настройки не трогать; разрешение на MCP не позволяет отменять активного writer — при конфликте дождаться его завершения. Это технический gate, не новый запрос согласования: при реальной невозможности изоляции сообщить конкретный blocker.

Разрешение распространяется только на временное отключение/восстановление существующих RepoWise MCP в рамках порученной работы. Оно не разрешает дополнительные init/generate/reindex/удаления, смену моделей, постоянную перемаршрутизацию, upgrade CLI без запроса или изменение исходников. Hooks/watchers и другие интеграции не входят в разрешение на MCP. До первого new-runtime access убедиться, что исключён автоматический доступ старого MCP; финальный reload не заменяет эту проверку.

```bash
uv tool install --force --python 3.13 \
  "repowise @ git+https://github.com/Kudrinetskiy/repowise.git@dab45b454de7a631ab2eb2f83b2b1fd96ec68663"
repowise --version
uv tool list --show-paths --show-version-specifiers
```

Ожидаемый номер версии — 0.65.0. Сам номер не доказывает fork: проверить direct_url.json установленного distribution, где vcs_info.commit_id должен равняться утверждённому полному SHA. Команду с неразрешённым pin исполнять нельзя. Публикация fork не устанавливает runtime и не мигрирует индексы.

Не заменять эту команду uv tool upgrade repowise, PyPI install, текущим main или локальным ".". Не удалять старое tool-окружение заранее. Если uv отсутствует, отдельно согласовать его установку; не устанавливать Homebrew/gh/дополнительные инструменты как побочный эффект.

### Обновление существующего индекса и формат векторов

- Действующий NumPy-индекс (`.repowise/vectors/manifest.json`) из 0.63 не требует повторного `init`, `generate` или `reindex` только из-за смены версии CLI. Проверить SQL integrity, ID, хеши страниц и манифеста, `last_sync_commit`, `last_docs_commit`, модель и размерность до и после. Если меняется только CLI, не синхронизировать код автоматически.
- В 0.65 при первом обычном `update`, включая `--dry-run`, форк применяет штатное дополнение схемы до чтения устаревших страниц. Без этого на базе 0.63 запрос мог упасть с `no such column: repositories.decision_vector_revision`. Предпросмотр не генерирует статьи и не записывает wiki/state. Возможны записи схемы и служебных данных. При ошибке открыть только нативную диагностику, не подменять обновление схемы командой `init`.
- Если семантический индекс остался **только** в LanceDB, 0.65 не переносит его в NumPy автоматически. После проверки совместимости и отдельного разрешения нужен `reindex` с выбранным embedder, не генерация вики. Старый mock не содержит семантических данных. При наличии обеих папок не считать старую копию полным откатом и не удалять её автоматически.

До рабочих баз проверить на синтетической базе предыдущей версии предпросмотр, структурный проход, сохранность prose и поиск. Для согласованного пилота на копии требуется отдельное разрешение. Исключённые из миграции индексы не открывать через новый CLI. Запрос семантического поиска может вычислить embedding запроса без переиндексации документов. Несовместимый маршрут не подключать.

Только если запрошена также структурная синхронизация одного самостоятельного индекса:

```bash
REPOWISE_SKIP_EDITOR_SETUP=1 repowise update /path/to/repository \
  --no-workspace --index-only --no-agents --dry-run
REPOWISE_SKIP_EDITOR_SETUP=1 repowise update /path/to/repository \
  --no-workspace --index-only --no-agents
repowise status /path/to/repository
repowise doctor /path/to/repository --format json
```

Preview уже открывает store; preservation и old-process isolation должны быть решены до него. При workspace использовать соответствующий --workspace/--repo маршрут. Не включать WIP через --working-tree без отдельного согласования.

До/после сравнить Git HEAD/WIP, модельные content/digest/model/timestamps/tokens и docs pointer, если их сохранность является требованием. Structural refresh может использовать embeddings, но не должен выдавать это за prose generation. При ошибке не запускать старый runtime на уже мигрированном store.

После успешного обслуживания автоматически восстановить прежние RepoWise MCP-подключения/enabled state уже на текущем совместимом runtime и проверить свежие routing/search/context; отдельное разрешение на это не нужно. Старая серверная сессия не становится новой от замены CLI на диске. Если host не умеет перезагрузить клиентские инструменты, сообщить о необходимом перезапуске приложения и не выдавать клиентское подключение за проверенное. При повреждении/нерешённой проблеме оставить соответствующий индекс изолированным и сообщить причину; несовместимые старые процессы не возвращать.

Telemetry — отдельная настройка пользователя. При выбранном отключении: repowise telemetry disable, затем telemetry status.

### 2A. Восстановление checkout и обновление самого форка

Исходники форка, глобальная установка через `uv tool` и индексы проектов независимы. Для работы установленного CLI не требуются checkout, его `.venv` и `dist`. Не путать просьбу подготовить форк с разрешением установить его, мигрировать индексы или вызвать LLM.

**Восстановить исходники.** Нужны Git с доступом к GitHub, uv, Python и make. Из согласованного родительского каталога, только если папки `repowise` ещё нет:

```bash
git clone git@github.com:Kudrinetskiy/repowise.git
cd repowise
git remote add upstream https://github.com/repowise-dev/repowise.git
```

Если checkout уже есть, использовать его. Сверить URL обоих remotes; не заменять неизвестный адрес и не отправлять изменения в upstream. До переключения веток проверить `git status --short --branch`, worktree, stash и локальные коммиты. Не трогать чужой WIP. Далее из корня форка, на чистом main:

```bash
git fetch origin main
git fetch upstream --tags
git rev-parse HEAD origin/main
git log --oneline -8 origin/main
```

При расхождении HEAD, origin/main или живого `git ls-remote origin refs/heads/main` остановиться и разобраться. Зафиксировать исходный полный SHA. Для одного лишь восстановления без обновления перейти к настройке окружения на текущем main.

**Перенести патчи на новый релиз.** Определить старый официальный тег по истории и версии в исходниках, новый — по запросу пользователя. Передать их как OLD_TAG и NEW_TAG (полные имена вида `v0.63.0`, без подстановки этого примера по умолчанию). Сверить SHA нового тега с официальным релизом; для annotated tag сравнивать разыменованный commit. Выполнять команды по шагам, прекращать при ошибке.

```bash
: "${OLD_TAG:?set OLD_TAG}" "${NEW_TAG:?set NEW_TAG}"
git merge-base --is-ancestor "$OLD_TAG" origin/main
git rev-parse "$NEW_TAG^{commit}"
git log --oneline "$OLD_TAG"..origin/main
git diff --stat "$OLD_TAG" origin/main -- packages tests skills/maintain-repowise
git switch -c "port-$NEW_TAG" "$NEW_TAG"
```

Для каждого контракта взять регрессионный тест из старого форка или адаптировать его к новой версии. Сначала проверить на чистом upstream: если поведение уже верно, оставить тестовое свидетельство без дублирования патча. Иначе воспроизвести ошибку, перенести минимальную правку, добиться прохождения и оформить отдельный смысловой коммит. Не переносить вслепую форматирование. Не потерять каталог `skills/maintain-repowise`: ветка от официального тега может его не содержать. Если upstream его не добавил, восстановить только этот каталог из origin/main перед адаптацией.

Проверить минимум: финальный ответ Codex без промежуточного текста; чистый stdout MCP и первый поиск; сохранность editor-файлов; file/symbol-карточки и Markdown при `--index-only` в single-repo, workspace и `--repo`; неизменность prose, digest и docs-pointer; восстановление на том же HEAD; tombstone, cleanup debt, FTS, векторы и повтор только неудачных embeddings; соответствие near-clone selection плану и генерации; учёт completed/failed/skipped и сохранение результатов restyle. Сверить с реальным diff, этот перечень не исчерпывающий.

**Окружение и проверки.** Сверить Makefile, pyproject.toml и uv.lock выбранной версии. Для базы 0.65 используется Python 3.13. Эквивалент `make install-dev` с явным Python и защитой lock-файла:

```bash
uv sync --locked --python 3.13 --all-packages --all-extras
uv run --locked repowise --version
uv run --locked repowise update --help
uv run --locked repowise generate --help
make test-fast
make build
```

Если синхронизация не проходит, не перезаписывать lock автоматически. Сначала запускать целевые тесты через `uv run --locked pytest` с конкретными путями, затем общий набор. Проверить изменённые Python-файлы через `uv run --locked ruff check` и `uv run --locked ruff format --check`, а также `git diff --check "$NEW_TAG" HEAD`. В 0.65 сборка — `uv build --all-packages`. На синтетическом индексе проверить миграцию предыдущей схемы, dry-run, сохранность прозы, реальные ID поиска, MCP и команды из skill. Не использовать рабочие базы и реальные модели для теста. Падения сравнить с чистым тегом в том же checkout; новые или необъяснённые ошибки блокируют выпуск.

**Публикация.** Зафиксировать проверенный SHA кода до отдельного коммита с pin. В skill и reference обновить версию, полный SHA и проверенные команды; сохранить `policy.allow_implicit_invocation: false`. Проверить обе копии через `quick_validate.py` из установленного skill-creator. Не публиковать локальные карты, пути, секреты и журналы. Установленную копию обновлять выборочно, сохраняя её локальное приложение.

До push проверить diff относительно прежнего origin/main, чистоту дерева и неизменность удалённого SHA. При разрешённой публикации и fast-forward использовать `git push origin HEAD:refs/heads/main`. Ветка от нового тега обычно расходится с форком: не форсировать автоматически. Только при явном согласовании замены истории и способа отката, с ранее записанным OLD_SHA, использовать `git push --force-with-lease="refs/heads/main:${OLD_SHA:?set OLD_SHA}" origin HEAD:refs/heads/main`. При отказе остановиться. Сверить удалённый main, локальный main и origin/main с опубликованным коммитом, проверить наличие тега-основы и pin в его истории. Убирать только свою уже влитую временную ветку.

**Установка — отдельная операция.** По запросу следовать разделу 2 с новым проверенным pin, проверить direct_url.json и совместимость MCP до доступа к живым данным. Не подменять pin вершиной main с документацией. Перед удалением checkout по запросу убедиться, что он опубликован, нет уникальных файлов или веток, работающих процессов, editable-зависимостей и ссылок MCP/hooks на локальную `.venv`. Не удалять глобальную установку, установленный skill или проектные индексы.

## 3. Независимый init и embedder

После inspection и подтверждённого отсутствия полноценного индекса предложить два независимых решения: интерактивная или явная установка; embedding search. Уже сделанный выбор повторно не спрашивать.

0.65 использует plan screen: Enter запускает показанный план, m меняет model/documentation selection, e редактирует advanced options, q — выход. Условный пункт s переключает this-repo-only/global setup, а не настройки. Читать реальные подписи; не учить пользователя всегда выбирать старые номера 1/2/3 или Advanced. Не отвечать за пользователя. Для embedder проверить доступный edit flow либо передать явно выбранный --embedder; не обещать отдельный вопрос в любом режиме.

Embedder пишет поисковые векторы, provider/model пишет prose; Distill сжимает tool output и не относится к semantic search.

- mock — full-text/структура работают, полноценной semantic similarity нет;
- ollama — локальные embeddings; нужна запущенная Ollama с выбранной embedding-моделью;
- hosted gemini/openai/openrouter/edenai — соответствующие credentials и одобрение передачи текста/расходов;
- fastembed и litellm — только при наличии соответствующих зависимостей и согласованных настроек; проверить фактическую доступность модели и место выполнения;
- auto — разрешать по текущему repo/config/env; проверить фактический pin после операции.

init --embedder принимает конкретное значение; для auto/wizard опустить флаг. reindex отдельно поддерживает auto и может предложить заменить keyless mock, поэтому не считать auto обещанием навсегда сохранить mock.

Если пользователь выбрал конкретно mxbai-embed-large:latest, проверить ollama list и согласовать pull при отсутствии. Только затем сохранить OLLAMA_EMBEDDING_MODEL в .repowise/.env с owner-only permissions, не печатая secrets. Существующую другую строку не дублировать и не перезаписывать без решения. Не выполнять этот блок при выборе mock/hosted/auto.

Независимый cold init, интерактивно:

```bash
repowise init /path/to/repository \
  --no-workspace --no-seed \
  --no-claude-md --no-agents --no-codex \
  --no-distill-hook --no-hook --no-editor-setup
```

При явном structural варианте добавить --no-prose и выбранный --embedder; при необходимости сначала --dry-run. --mode fast означает индекс без documentation, а --no-prose standard строит documentation из кода без prose LLM; не путать их.

При явном model-written варианте добавить --prose и уже выбранные --provider, --model, --reasoning, --wiki-style, --concurrency, --embedder. Сначала --dry-run; реальную команду выполнить после одобрения плана/стоимости, заменив --dry-run на --yes. Не выдавать безусловный пример с конкретной моделью за пользовательское решение.

Для ephemeral credentials дополнительно использовать --no-save-key или REPOWISE_NO_SAVE_KEY=1: 0.65 по умолчанию может сохранять использованный ключ в .repowise/.env. Не менять существующую credential policy молча.

При interruption сохранить checkpoint; init --resume запускать в том же checkout с проверенными настройками и прежними opt-outs. Не переносить resume state в другой worktree.

## 4. Git exclude и editor/hook policy

Локальный индекс не должен случайно попасть в commit. После разрешения на локальную настройку использовать git rev-parse --git-path info/exclude и добавить .repowise/; .mcp.json исключать, если он действительно локальный. Проверить git check-ignore и git status. Не менять общий .gitignore и не объявлять любой командный .mcp.json личным файлом без inspection.

Current --no-editor-setup покрывает editor-setup lifecycle: machine registration, project editor files и установку post-commit hook. Явные --no-claude-md --no-agents --no-codex --no-distill-hook --no-hook остаются defense in depth для init; не переносить неподдерживаемые init-флаги в update. REPOWISE_SKIP_EDITOR_SETUP=1 подавляет editor refresh, но не отдельный coverage-hook sync. Этот sync по сохранённой policy может добавить или удалить свои entries в `.claude/settings.local.json` даже при editor opt-out. Поэтому нельзя обещать полную неизменность settings только по этим флагам; применяется общий write-boundary gate. Уже существующие интеграции не удалять и не отключать без отдельного решения пользователя.

init/update рецепты сохраняют --no-agents. generate/restyle этого флага не имеют и не создают AGENTS.md. Проверять пользовательские файлы относительно preflight, не только факт их наличия.

Не включать hook install, watch или Distill bundle автоматически. Post-commit update может обращаться к provider для вспомогательной работы; отсутствие прямой API-цены не означает отсутствие расхода лимитов. Не удалять чужой hook как «исправление» без inspection/approval.

Ручной repowise distill допустим только в рамках локальных routing rules. При [repowise#<ref>: ... omitted] раскрывать repowise expand <ref>, не повторять исходную команду. Не включать автоматический rewrite ради одного запроса.

## 5. Плагин Codex, прямой MCP и workspace

Выбрать один маршрут к индексу. Сверить `codex mcp list`, `codex plugin marketplace list`, `codex plugin list`, пользовательские и проектные настройки, а также активные серверы в `/mcp`. Если уже есть прямой RepoWise MCP, сначала установить его назначение, аргументы, окружение и состояние. Переход на плагин с отключением прямой регистрации требует согласования; не запускать оба маршрута и не удалять настройки автоматически.

### Плагин Codex из форка

Использовать официальный плагин без изменений: в [маркетплейсе форка](https://github.com/Kudrinetskiy/repowise/blob/main/.agents/plugins/marketplace.json) имя источника — `repowise`, имя плагина — `codex`, каталог — `./plugins/codex`. Плагин не устанавливает CLI. Сначала отдельно установить через uv закреплённый CLI из раздела 2 и убедиться, что именно его `repowise` и `repowise-augment` доступны в PATH процесса Codex. Обновление маркетплейса не обновляет CLI и наоборот.

После разрешения на установку, подготовки workspace и проверок из разделов 1–2 выполнить только отсутствующие шаги. Если имя маркетплейса уже занято, сверить источник до установки; не подменять его.

```bash
codex plugin marketplace add Kudrinetskiy/repowise
codex plugin add codex@repowise
codex plugin list --marketplace repowise --json
codex mcp get repowise --json
```

Для уже установленного `codex@repowise` из этого форка не регистрировать маркетплейс заново. Сверить URL до обновления. В Codex CLI 0.161.0 обновление изменившегося источника также обновляет кеш плагина:

```bash
codex plugin marketplace upgrade repowise --json
codex plugin list --marketplace repowise --json
codex mcp get repowise --json
```

Сверить ревизию источника с опубликованным коммитом, `installed`, `enabled`, manifest и фактическую версию плагина (здесь `0.13.0`). Не менять доверие хуков. Замена файлов не перезапускает уже запущенный сервер; проверить в новом процессе, а после перезапуска приложения — в самом клиенте.

В новой сессии проверить в `/plugins` источник и состояние плагина. Он поставляет семь навыков: `architectural-decisions`, `change-review`, `code-health`, `codebase-exploration`, `dead-code-cleanup`, `pre-modification-check`, `settings`. Этот набор не заменяет отдельный `maintain-repowise`. Опциональные хуки `SessionStart` и `PostToolUse` вызывают `repowise-augment --client codex`. Проверить их в `/hooks`; разрешать только по согласованию, не дублировать проектными хуками. Наличие MCP не доказывает запуск хуков.

Для эксклюзивного обслуживания учитывать и сервер плагина. По правилам временной изоляции из раздела 2 перекрыть его доступ и автоперезапуск, затем восстановить исходное состояние и проверить маршрут в новой сессии. Отключение только прямой записи не изолирует плагин. Если доступно только отключение плагина целиком с затрагиванием его навыков и хуков, это выходит за разрешение на паузу MCP: остановиться до открытия хранилищ и согласовать действие.

### Выбор корня

В Codex CLI 0.161.0 прямая запись `[mcp_servers.repowise]` с `enabled = false` перекрывает **одноимённый** MCP плагина. Признак: навыки и хуки загружены, но сервер не отдаёт инструменты. Перед согласованным переходом зафиксировать исходные аргументы, настройки и правила отдельных инструментов. После установки плагина убрать только старую прямую регистрацию с её вложенными таблицами, если они не нужны; не потерять нестандартные ограничения доступа. Не оставлять отключённую секцию под тем же именем. В каталоге основного проекта проверить `enabled: true`, команду `repowise`, аргументы `["mcp"]` и фактическую выдачу инструментов в новом процессе Codex. Для отката сначала отключить плагин, затем восстановить прямую запись с действующим путём workspace.

В `plugins/codex/.mcp.json` задано `repowise mcp` без пути. CLI определяет репозиторий по рабочему каталогу процесса и ищет `.repowise-workspace.yaml` вверх по дереву. Для работы из основного репозитория поместить согласованный локальный файл в `/path/to/primary/.repowise-workspace.yaml`, открывать Codex в этом корне и задать абсолютные пути с уникальными alias. Соседний каталог с отдельным workspace автоматически не обнаружится. Если нужен фиксированный корень независимо от рабочего каталога, выбрать вместо плагина прямую регистрацию `repowise mcp /path/to/workspace`; для принудительного single-repo — `repowise mcp /path/to/repo --no-workspace`.

После обнаружения workspace в 0.65 вызов без `repo` может выбрать участника по корням, которые передал клиент (для HTTP приоритет имеет явный `?repo=`), затем действует выбор по умолчанию. Корни клиента не регистрируют отсутствующие репозитории. Для проверок и межрепозиторной задачи всегда явно передавать alias и сверять фактический путь ответа. В linked worktree проверить собственный индекс и commit независимо от основного checkout.

Пример для нового локального workspace:

```yaml
version: 1
default_repo: primary
repos:
  - path: /path/to/primary
    alias: primary
    is_primary: true
  - path: /path/to/secondary
    alias: secondary
```

Root/aliases/default и shared environment утверждает пользователь. Для существующего workspace готовый здоровый индекс регистрировать через workspace add /path/to/repo --alias <ALIAS> --no-index; default add запускает indexing. Не повторять init готового индекса.

При переносе не заменять существующий YAML примером: сохранить поля и метаданные участников, разрешить относительные пути от прежнего корня. Не перезаписывать `.repowise/.env` основного репозитория и не переносить автоматически данные `.repowise-workspace/`. Сверить окружение процесса и `.repowise/.env` стартового корня: MCP не объединяет окружения всех участников. До подключения проверить совместимость embedder/model всех aliases. Не публиковать локальные пути, метаданные и секреты; проверить локальные исключения Git по разделу 4. Регистрация не разрешает migration/генерацию.

Проверки: `repowise workspace list <ROOT>`, полный `repowise doctor <ROOT> --workspace --format json`; после перезапуска из целевого каталога проверить в `/mcp` единственный ожидаемый маршрут, через `list_repos` сверить корень, default, все alias и пути. Выполнить read-only запрос с явным выбором каждого alias. При несовпадении проверить рабочий каталог и источник регистрации до обслуживания индекса. Workspace diagnostics — информация о связях, не замена health.

## 6. Worktree и переписанная история

В 0.65 seeding связано с healthy base checkout, определяемым через Git common-dir. Init сохраняет проверку ancestry seed commit. Но auto-seeding незаполненного linked worktree через update допускает diverged history (require_ancestor=False), если stored commit доступен в target; затем выполняется catch-up. Поэтому отсутствие ancestry не означает невозможность любого поддерживаемого seed-маршрута. Проверить конкретную команду, candidate и runtime. --no-seed для init сознательно выбирает cold init. Не копировать .repowise вручную и не запускать update только ради seeding без разрешения на эту мутацию.

Если worktree уже имеет собственный совместимый индекс, обновлять его. Для soft reset/squash/rebase сначала выбрать существующий стабильный base в этой истории, затем inspect dry-run:

```bash
REPOWISE_SKIP_EDITOR_SETUP=1 repowise update /path/to/repository --no-workspace --no-agents \
  --index-only --since <BASE_COMMIT> --dry-run
```

После проверки диапазона и разрешения повторить без --dry-run. Сам skill не разрешает soft reset/rebase. Не угадывать base по другой задаче/checkout. При несовместимом inherited state сначала диагностировать, затем отдельно согласовать recoverable move/rebuild, без автоматического удаления или init --force. Готовые ветки сохранены в Recipes 9–10 основного skill.

## 7. Update и model-written prose

Обычный update синхронизирует структуру/Git/health/file pages. Он не доказывает обновления существующей concept prose; docs-enabled путь может использовать provider для вспомогательной работы. --index-only исключает documentation provider work, но embeddings остаются отдельным механизмом.

Workspace и отдельная команда теперь используют общую блокировку участника. Отложенный из-за занятой блокировки update не засчитывать как завершённый. Проверить исходный процесс, затем его результат и фактический sync, не удалять lock. Блокировка не заменяет изоляцию MCP при смене runtime.

В исправленном workspace-пути существующая wiki, включая docs_mode=llm, получает тот же structural refresh file_page/symbol_spotlight, что и single-repo. Переданные --index-only/--no-docs сохраняются: concept prose и docs pointer не переписываются, documentation LLM не вызывается; embeddings могут вычисляться. Fast/no-wiki остаётся graph/index-only и не повышается автоматически до full wiki. Проверить содержимое затронутых структурных страниц и новые eligible пути по native selection, а не только sync=HEAD, старые timestamps или успешный doctor. Workspace dry-run показывает выбор members, не точный page plan.

Если старый workspace-проход уже продвинул sync без обновления страниц, установка исправления сама по себе не возвращает пропущенный диапазон. После read-only диагноза и отдельного разрешения проверить concrete-repo index-only --since с доказанным предыдущим sync-коммитом через dry-run; реальный проход требует согласованного scope. Не править markers, не подменять это --docs/generate/reindex и не обещать исправление от идентичного current-HEAD workspace retry.

--working-tree явно добавляет uncommitted staged/unstaged/untracked inputs в выбор изменений. Он не является переключателем между живыми файлами и Git blobs: обычный parser тоже читает live source. Совпадение marker HEAD само по себе не доказывает committed-only input. Не добавлять флаг без разрешения и не запускать обычный update как обход требования «только коммит», когда входы dirty.

--docs не заменяет generate. --full поднимает один fast index до полного, а на полном model-written индексе может сгенерировать устаревшие страницы: сначала --full --dry-run, затем отдельно одобренная мутация. Это не full-project refresh всех уже написанных страниц и не structural-only операция. При workspace --full требует один --repo.

Выбор model generation:

- semantic claims одной подсистемы устарели — generate --path <PREFIX> --cascade full;
- известны exact IDs — repeatable --page <ID> --cascade full;
- ещё template/unwritten — --unwritten --cascade none;
- явно нужен полный refresh — --all;
- меняется стиль — restyle <STYLE>, без dry-run.

Добавлять только согласованные provider/model/reasoning/concurrency. Все generate сначала --dry-run; сохранить exact planned IDs и cascade dependents, показать scope/cost, после одобрения повторить без dry-run с UTC boundary. Cascade expansion — не автоматическое разрешение на чужие подсистемы. restyle подтверждать по фактическим prompt; same-style cleanup тоже требует явной цели.

При interruption идентичный restyle использует checkpointed persistence; при stale/contamination/неизвестном failure не повторять команду вслепую.

## 8. Acceptance, accounting и contamination

В исправленной 0.65 план исключает пустые модули без символов, зависимостей и дочерних частей. Для `--all` источником списка сценариев служит текущий граф, а не все сохранённые `flow_page`. Выбытие из рейтинга не означает удаления функции. Исчезнувшие после объединения модули сверять с `page_archive` по ID, причине, преемнику и сохранённому тексту.

Если после старого запуска осталась устаревшая статья о сценарии, сначала проверить `repowise generate <REPO_ROOT> --stale --cascade none --dry-run` с выбранными настройками. При `--all` или `--stale` проверить конкретные `Stale flow to retire`, число генераций и дополнительные задачи анализа решений. При нуле вызовов и согласованном списке можно повторить без `--dry-run`: текст сохраняется в SQL, статья исключается из обоих поисковых хранилищ без новой генерации. Проверить tombstone, отсутствие долга очистки, неизменность остальных статей и docs pointer, полный doctor. Для такого прохода без генерации новый checkpoint не нужен. При неполном результате не повторять тот же запуск вслепую. Ошибка графа, пустая выборка или закреплённая статья не дают основания для автоматического снятия.

Переиспользование ответа модели и побайтное совпадение итоговых полей — разные проверки. Если изменились связи, автоматически сформированный текст зависимостей или digest, сверить историю и отдельно указать отличие, не засчитывая его как совпадение хешей.

В текущем pin при явно сохранённом Ollama повторный config-pass не вычисляет заново уже успешно записанный в этом же запуске точный payload, если совпадают store/table/model/endpoint/dimensions. Изменённый payload, неполный результат или неизвестная совместимость не переиспользуются; для других embedders сохраняется прежний консервативный путь. Это не persistent cache.

При `first_person` генератор делает одну повторную попытку: просит убрать реплики автора, предложения помощи и описания процесса, переписать текст от лица кода и проверить местоимения. Это не гарантия успеха. Двойной отказ не разрешает записать невалидный текст или молча повторить весь запуск. Сверить ID, checkpoint, сохранённый текст и провайдера; отдельно согласовать точечное восстановление.

Ошибка SQLite `database disk image is malformed` означает неуспех обслуживания независимо от exit code и необязательных warning. Изолировать повреждённый индекс; сначала native mode=ro integrity-диагноз, не повторный update/reindex/init/doctor --repair. Восстановление и страховая копия требуют отдельного разрешения. Проверить полный integrity/FK, сохранность всех не затронутых данных, prose и векторов до замены рабочей базы; копию удалять только после итоговой проверки и согласно решению пользователя. Конкретный ремонт из другого проекта не превращать в универсальный рецепт.

Полный doctor --format json (не --quick) проверяет нужные stores/MCP. --quick сознательно пропускает запуск MCP и reconciliation vector/FTS. Проверять структурированные поля `level` и `detail` каждого нужного check, exit code, пропущенные проверки. JSON выходит 1 при failed check; warn не равен fail. Optional/version warning классифицировать отдельно, не скрывать и не запускать repair автоматически. Старое All checks passed! не является универсальным парсером CLI.

Требуемые критерии установить для операции: exact sync HEAD, eligible SQL/vector/FTS sets и drift, stale state, docs pointer/prose preservation или scope-written output, фактический MCP smoke при наличии регистрации. Raw wiki_pages count не равен eligible search set; excluded/below-floor/tombstone строки не должны провоцировать лишний reindex.

В закреплённом fork doctor сравнивает eligible SQL/vector IDs и отдельно показывает raw SQL pages. Tombstones и намеренно неиндексируемые страницы не создают ложный drift; реальные missing/orphan IDs, включая одинаковые количества разных IDs, остаются FAIL. Неизвестное/нечитаемое configured store не выдаётся за OK. Явный mock без vector store отмечается WARN с semantic search off. В старой/официальной 0.63 raw счётчик может ошибаться; не удалять SQL-историю и не перестраивать здоровые векторы ради нуля.

Для structural-only результата требуется отсутствие нерешённых stale structural pages в согласованном repair scope, не глобальный ноль stale pages. Сохранённую stale model-written concept prose перечислить отдельно без регенерации: её наличие не разрешает generate и не превращает успешный structural refresh в незавершённый structural repair. Все doctor warnings/failures по-прежнему разобрать и сообщить; такой результат не означает полностью чистую wiki или безусловный PASS всего doctor.

Если выбраны pages старого renderer, отдельно подтвердить актуальность их metadata.render_key относительно текущего renderer и сохранённых indexed subject hashes. Freshness=fresh, совпавший глобальный fingerprint и старые timestamps не доказывают исполнения выбранного refresh. Pinned fork передаёт эту работу в structural repair и проверяет текущий подписанный parse cache перед idle-выходом, не читая source-only WIP. Диагностика отсутствующего, повреждённого, слишком большого или небезопасного кеша означает неизвестный результат проверки, не PASS. При несовпадении ключей сначала read-only диагноз; не продвигать markers вручную, не менять docs_mode и не запускать generate/reindex. После исправления причины и согласования recovery scope используется тот же Recipe 1A с --index-only.

Для generate/restyle exact .repowise/jobs/<ID>.json — основной execution record. Выбирать checkpoint по emitted ID либо repo/provider/model/UTC/plan, а не только по newest. SQL generation_jobs может описывать другой cli_update.

Invariant: planned = completed + failed + skipped. Сверять exact IDs, disjoint sets, counters и skip_reasons. Native written/unchanged/retired сохранять отдельно; completed включает reused/unchanged. Written требует current-run persistence; unchanged — current native outcome и совпадение pre-run content/hash. Старый timestamp или metadata_json.reused_from_prior_run от давнего run сами по себе недостаточны.

После model work выполнить основной skill accounting-скрипт и schema-aware mode=ro SQLite audit content и optional digest. Marker scan — поиск кандидатов, не доказательство полной чистоты; проверить approved written/reused scope. Digest-only leaked commentary тоже contamination. Ranked search не гарантирует все SQL matches. Патч final-only Codex не очищает старые записи автоматически.

Не выводить успех из Generating pages, общего page count, cumulative tokens, $0.00, exit zero или checkpoint completed без accounting. При полном prose результате проверить --unwritten --cascade none --dry-run: stubs не должны оставаться; для targeted scope глобальный ноль не требовать.

Partial result останавливает новые мутации, но не безопасную диагностику: сохранить исходную команду/output/exit/plan/checkpoint/UTC. Для читаемого совместимого индекса в одобренном scope проверить SQL rows/versions, content/digest, status и full doctor. При corruption или неясной читаемости базы приоритет у native read-only SQLite: не запускать status/doctor/MCP до согласованного и проверенного восстановления. Эти CLI-команды не являются filesystem-read-only и могут мигрировать схему/запускать MCP, поэтому прежние isolation/identity gates сохраняются. Skipped_no_file_contexts требует причины/context fix, не идентичного retry. Не называть silent drop «приблизительной оценкой» без доказательства.

## 9. Vector repair и продолжение

Reindex не пишет prose, но пишет embeddings и может вызвать внешний API. Это отдельное разрешение. Не запускать его после каждого successful update и не ремонтировать raw-count разницу при совпадающих eligible sets.

Обычный `update` 0.65 может удалять лишние векторы страниц и решений, включая tombstone, без повторного embedding. Штатная очистка выполняется по возможности: сбой может попасть только в debug-лог. Она не доказывает отсутствие orphan ID и не заменяет повтор сохранённых неудачных удалений в форке. Сначала сверить фактические ID; не запускать отдельное ручное удаление профилактически.

При смене модели `reindex` заменяет прежние сегменты читаемого хранилища при первой успешной записи, а не после завершения всей операции. Не перемещать живой каталог заранее. Последующая ошибка может оставить частичный результат, а нечитаемый store может быть сброшен. Заранее определить политику восстановления и свободное место.

Перед выбором reindex проверить `.repowise/cleanup-debt.json` и исходную ошибку cleanup (Recipe 11D). Неудачное удаление swept SCC/symbol/file ID — не отсутствие embeddings. В текущем pin отдельно одобренный обычный update обрабатывает сохранённый долг и при неизменных HEAD/config: single-repo, workspace, выбранный alias и workspace-docs. Очистка выполняется под update-lock, без генерации страниц/embeddings; SQL повторно проверяет ownership/freshness. Ожившая собственная страница отменяет старое намерение удаления, сохраняя поиск; чужие/неподдерживаемые IDs и повреждённый ledger блокируют очистку. При постоянном сбое IDs остаются в очереди, CLI сообщает ошибку без full-index fallback. Preview и занятая блокировка долг не очищают. После одобренного Recipe 1A/12C сопоставить exact debt и eligible SQL/FTS/vector sets, сохранить prose/docs-pointer; одного no-op сообщения недостаточно. Не редактировать/обнулять ledger и не вызывать delete API самостоятельно.

При diagnosed missing vectors с тем же embedder/model можно согласовать reindex . --embedder <EMBEDDER>. Если явно доказана memory/timeout проблема, меньший --batch-size допустим после классификации причины, не бесконечный retry.

Если все orphan IDs — SQL template file_page tombstones и их target отсутствует одновременно в живом дереве (включая symlinks), HEAD и Git index, применим точечный Recipe 11C без reindex. Нужны отдельное разрешение на exact IDs, остановленные writers/MCP и preview receipt проверенного helper из scripts/cleanup_tombstone_vectors.py. Apply повторно проверяет root/HEAD/полный vector-ID fingerprint и весь допустимый набор, затем удаляет только утверждённые векторы. Никаких SQL/source/prose/state изменений или embeddings; после операции — точное равенство оставшихся IDs и полный doctor/preservation audit. Смешанный набор, отсутствующая SQL-строка, model-written/другой тип страницы, существующий файл или изменённые inputs блокируют этот рецепт. Одобрение одного набора не распространяется автоматически на другие repo.

Для delete-only recovery сохранённого долга после диагностики отдельно согласовать обычный update по Recipe 1A/12C; force/full не нужны. Постоянная ошибка останавливает новые мутации, но не безопасные postchecks. Несоответствия условиям 11C недостаточно для выбора полного reindex. Только после исключения узкой tombstone-очистки и deferred-delete ветки выбирать действительно обоснованный clean rebuild damaged/orphaned store либо утверждённую смену embedder/model (11B), с отдельным разрешением и recoverable vector-store backup вне repo. Не двигать healthy store автоматически. До удаления/перемещения проверить exact path, ownership, active use и recovery need. Сохранить backup до eligible-set/semantic/full doctor acceptance. При failed rebuild оставить оба каталога и сообщить точное состояние.

Doctor --repair может выполнять другие действия; не использовать его вместо диагностики. После завершения согласованных критериев остановиться; повторный аудит и дополнительные repair/generation не являются частью обычного обслуживания.

## Источники текущей проверки

- Проверять help закреплённого CLI и реальный результат каждой команды, а не версию в шапке.
- Критерии 0.65: отдельные single-repo, workspace и alias `--index-only` проходы сохраняют prose и docs pointer, обновляют файл/символ и FTS; перенос векторов подтверждается идентичными ID/значениями и MCP-поиском.
- `doctor --quick` не закрывает проверку поиска. Полный `doctor --format json` и сопоставление хранилищ выполняются отдельно.
- Изучать реализацию `update_cmd/catch_up.py` перед `update --full`; на полном LLM-индексе это может быть генерация, не structural-only.
