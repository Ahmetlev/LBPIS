# Лабораторная работа № 5. Диаграмма классов приложения

```mermaid
classDiagram
    direction TB

    class UserRole {
        <<enumeration>>
        APPLICANT
        OFFICER
        ADMIN
    }

    class ApplicationStatus {
        <<enumeration>>
        SUBMITTED
        IN_REVIEW
        AWAITING_VISIT
        AWAITING_ISSUANCE
        NEEDS_SUPPLEMENT
        COMPLETED
    }

    class EntryGoal {
        <<enumeration>>
        WORK
        NON_WORK
    }

    class FindingAssessment {
        <<enumeration>>
        COMPLIANT
        NEEDS_CORRECTION
        WARNING
    }

    class SessionService {
        -int codeTtlSeconds
        +requestSmsCode(phone: String) bool
        +verifySmsCode(phone: String, code: String) String
        +loginStaff(login: String, password: String) String
        +requireApplicant(sessionToken: String) UUID
        +requireOfficer(sessionToken: String) UUID
        +requireAdmin(sessionToken: String) UUID
    }

    class ApplicationController {
        +submitApplication(sessionToken: String, command: SubmitApplicationCommand) SubmitResult
        +supplementApplication(sessionToken: String, appId: UUID, command: SupplementCommand) SubmitResult
        +getMyApplications(sessionToken: String) List~Application~
        +getApplicationForReview(sessionToken: String, appId: UUID) ApplicationReviewDetails
        +startReview(sessionToken: String, appId: UUID) Review
        +saveReviewFindings(sessionToken: String, reviewId: UUID, findings: List~FindingDto~) Review
        +admitVisit(sessionToken: String, reviewId: UUID) Review
        +requestDocuments(sessionToken: String, reviewId: UUID) Application
        +recordProcedure(sessionToken: String, appId: UUID, recordNumber: String, date: Date) Result
        +completeApplication(sessionToken: String, appId: UUID) Application
        +getAvailableServices(sessionToken: String) List~Service~
        +getAvailableDivisionsAndSlots(sessionToken: String, serviceId: UUID) List~DivisionAvailability~
    }

    class AdminController {
        +upsertService(sessionToken: String, dto: ServiceDto) Service
        +upsertDivision(sessionToken: String, dto: DivisionDto) Division
        +createSlots(sessionToken: String, divisionId: UUID, slots: List~SlotDto~) List~Slot~
        +getStatistics(sessionToken: String) StatisticsReport
    }

    class ApplicationForm {
        +submit(sessionToken: String, command: SubmitApplicationCommand) void
    }

    class ApplicationValidator {
        -List~String~ allowedMimeTypes
        -long maxFileSizeBytes
        +validateSubmission(command: SubmitApplicationCommand) ValidationResult
        +validateAttachments(files: List~AttachmentDto~) ValidationResult
        +validateDates(goal: EntryGoal, entryDate: Date, appliesForPatent: bool, patentDate: Date?, stayDays: int) ValidationResult
    }

    class FingerprintingPolicy {
        -int workDeadlineDays
        -int nonWorkStayThresholdDays
        -int nonWorkDeadlineDays
        +evaluateApplicabilityAndDeadline(command: SubmitApplicationCommand) ApplicabilityDecision
        +evaluateApplicability(goal: EntryGoal, stayDays: int, hasPrevPrints: bool) ApplicabilityResult
        +calculateDeadline(goal: EntryGoal, entryDate: Date, appliesForPatent: bool, patentDate: Date?) Date
        +checkOverdue(calculatedDeadline: Date, procedureDate: Date) bool
        +isSlotAfterDeadline(slotDate: Date, calculatedDeadline: Date) bool
    }

    class ApplicationService {
        +submitApplication(applicantId: UUID, command: SubmitApplicationCommand) SubmitResult
        +supplementApplication(applicantId: UUID, appId: UUID, command: SupplementCommand) SubmitResult
        +getApplicationForReview(officerId: UUID, appId: UUID) ApplicationReviewDetails
        +startReview(officerId: UUID, appId: UUID) Review
        +saveReviewFindings(officerId: UUID, reviewId: UUID, findings: List~FindingDto~) Review
        +admitVisit(officerId: UUID, reviewId: UUID) Review
        +requestDocuments(officerId: UUID, reviewId: UUID) Application
        +recordProcedure(officerId: UUID, appId: UUID, recordNumber: String, procedureDate: Date) Result
        +completeApplication(officerId: UUID, appId: UUID) Application
        +getApplicantApplications(applicantId: UUID) List~Application~
        +getStatistics() StatisticsReport
    }

    class CatalogService {
        +getAvailableServices() List~Service~
        +getAvailableDivisionsAndSlots(serviceId: UUID) List~DivisionAvailability~
        +saveService(dto: ServiceDto) Service
        +saveDivision(dto: DivisionDto) Division
        +generateSlots(divisionId: UUID, slots: List~SlotDto~) List~Slot~
    }

    class ApplicationRepository {
        +beginAndLockSlot(slotId: UUID, serviceId: UUID) LockedContext
        +save(changeSet: ApplicationChangeSet) SaveResult
        +commit() CommitResult
        +rollback() void
        +rollbackIfActive() void
        +findById(appId: UUID) Application
        +findByApplicant(applicantId: UUID) List~Application~
        +countByStatus() Map~ApplicationStatus, int~
    }

    class DivisionAvailability {
        +UUID divisionId
        +String name
        +String address
        +List~Slot~ freeSlots
    }

    class CatalogRepository {
        +findActiveServices() List~Service~
        +findAllDivisions() List~Division~
        +findFreeSlots(divisionId: UUID) List~Slot~
        +saveService(service: Service) Service
        +saveDivision(division: Division) Division
        +saveSlots(slots: List~Slot~) List~Slot~
    }

    class User {
        +UUID id
        +String fullName
        +String? phone
        -String? staffLogin
        -String? passwordHash
        +UserRole role
        +DateTime createdAt
        +isStaff() bool
    }

    class Service {
        +UUID id
        +String code
        +String name
        +String description
        +bool isActive
        +activate() void
        +deactivate() void
    }

    class Division {
        +UUID id
        +String name
        +String address
        +String phone
        +String workSchedule
        +updateSchedule(schedule: String) void
    }

    class Slot {
        +UUID id
        +UUID divisionId
        +Date slotDate
        +Time startTime
        +Time endTime
        +bool isAvailable
        +reserve() void
    }

    class Application {
        +UUID id
        +UUID applicantId
        +UUID serviceId
        +UUID slotId
        +EntryGoal entryGoal
        +Date entryDate
        +int plannedStayDays
        +bool hasPreviousFingerprinting
        +bool appliesForPatent
        +Date? patentApplyDate
        +Date calculatedDeadline
        +ApplicationStatus currentStatus
        +DateTime createdAt
        +createNew(applicantId: UUID, cmd: SubmitApplicationCommand, deadline: Date) ApplicationChangeSet$
        +transitionTo(newStatus: ApplicationStatus, actorId: UUID, comment: String) StatusEvent
        +canBeCompleted() bool
    }

    class Document {
        +UUID id
        +UUID applicationId
        +String documentKind
        +String fileName
        +String mediaType
        +bytes fileContent
        +DateTime uploadedAt
        +isMandatoryKind() bool
    }

    class ApplicationReviewDetails {
        +Application application
        +List~Document~ documents
    }

    class Review {
        +UUID id
        +UUID applicationId
        +UUID officerId
        +DateTime startedAt
        +DateTime? finishedAt
        +String? decision
        +hasAllMandatoryFindings() bool
        +complete(decision: String) void
    }

    class Finding {
        +UUID id
        +UUID reviewId
        +String requirementCode
        +FindingAssessment assessment
        +String comment
        +requiresApplicantAction() bool
    }

    class Result {
        +UUID id
        +UUID applicationId
        +UUID officerId
        +String recordNumber
        +Date procedureDate
        +DateTime? issuedAt
        +formatConfirmation() String
    }

    class StatusEvent {
        +UUID id
        +UUID applicationId
        +UUID actorId
        +int eventNumber
        +ApplicationStatus? fromStatus
        +ApplicationStatus toStatus
        +String comment
        +DateTime occurredAt
    }

    ApplicationForm --> ApplicationController : отправляет команду
    ApplicationController --> CatalogService : запрашивает подразделения и свободные слоты
    CatalogService ..> DivisionAvailability : формирует
    ApplicationController --> SessionService : проверяет сеанс
    ApplicationController --> ApplicationService : делегирует операции
    AdminController --> SessionService : проверяет права админа
    AdminController --> CatalogService : управляет справочниками
    AdminController --> ApplicationService : запрашивает статистику

    ApplicationService --> ApplicationValidator : валидирует входные данные
    ApplicationService --> FingerprintingPolicy : применяет правила п. 2.1–2.2
    ApplicationService --> ApplicationRepository : управляет транзакциями
    CatalogService --> CatalogRepository : читает и сохраняет справочники

    ApplicationRepository ..> Application : сохраняет / загружает
    CatalogRepository ..> Service : управляет
    CatalogRepository ..> Division : управляет
    CatalogRepository ..> Slot : управляет

    User "1" --> "0..*" Application : подаёт
    User "1" --> "0..*" Review : проводит
    User "1" --> "0..*" Result : оформляет
    User "1" --> "0..*" StatusEvent : инициирует

    Service "1" --> "0..*" Application : определяет услугу
    Division "1" --> "0..*" Slot : предоставляет расписание
    Slot "1" --> "0..1" Application : бронируется под

    Application "1" *-- "1..*" Document : содержит вложения
    Application "1" *-- "0..*" Review : проверяется
    Application "1" *-- "0..1" Result : завершается результатом
    Application "1" *-- "1..*" StatusEvent : фиксирует историю
    Review "1" *-- "0..*" Finding : включает оценки

    User --> UserRole
    Application --> ApplicationStatus
    Application --> EntryGoal
    Finding --> FindingAssessment
```

Диаграмма классов (`classDiagram`) проектирует объектно-ориентированную структуру приложения для оказания государственной услуги **«Дактилоскопия и фотографирование»** (раздел 2, пункты 2.1–2.2 дорожной карты). Модель объединяет сущности предметной области из [ER-модели](er.md), роли и прецеденты из [диаграммы прецедентов](use_case.md), а также сервисные объекты, задействованные в [диаграмме последовательностей классов](class_sequence.md).

Система разделена на три архитектурных слоя для соблюдения принципа единственной ответственности

1. **Слой управления и аутентификации (Controllers & Auth)**
   * `SessionService` — обеспечивает регистрацию и вход заявителей по номеру телефона и одноразовому SMS-коду (`requestSmsCode`, `verifySmsCode`), служебную авторизацию сотрудников и администраторов (`loginStaff`), а также проверку токенов и ролей (`requireApplicant`, `requireOfficer`, `requireAdmin`).
   * `ApplicationController` — точка входа для пользовательских сценариев заявителя и сотрудника МВД/ПВС: приём первичного заявления (`submitApplication`), отправка доработок (`supplementApplication`), просмотр истории (`getMyApplications`), проведение проверки (`getApplicationForReview`, `startReview`, `saveReviewFindings`, `admitVisit`, `requestDocuments`), фиксация очного прохождения процедуры (`recordProcedure`) и отдельное завершение заявки (`completeApplication`).
   * `AdminController` — точка входа для административных сценариев (`UC17`–`UC20`): управление услугами (`upsertService`), подразделениями МВД/ПВС (`upsertDivision`), расписанием слотов (`createSlots`) и просмотр статистики (`getStatistics`).

2. **Слой прикладной логики и предметных правил (Services & Domain Policies)**
   * `ApplicationValidator` — выполняет формальную проверку входных команд, обязательных реквизитов анкеты, логической согласованности дат и допустимых форматов и размеров сканов. `validateDates` требует дату обращения за патентом при трудовой цели и `appliesForPatent = true`. В остальных случаях пустая дата допустима. Расчёт срока запускается после успешной валидации.
   * `FingerprintingPolicy` — инкапсулирует бизнес-правила пунктов 2.1 и 2.2 дорожной карты: определяет применимость процедуры (`evaluateApplicability`), рассчитывает нормативный крайний срок (`calculateDeadline`) — **30 календарных дней со дня въезда для цели «работа» (при этом дата обращения за патентом заменяет 30-дневный срок только в том случае, если обращение за патентом происходит раньше)** либо **90 календарных дней со дня въезда для иных целей пребывания свыше 90 суток**, а также сравнивает с рассчитанным сроком дату выбранного слота (`isSlotAfterDeadline`) и фактическую дату процедуры (`checkOverdue`).
   * `ApplicationService` — координирует жизненный цикл обращения: управляет транзакциями при подаче заявки, запускает цикл проверки и возврата на доработку, контролирует наличие подтверждённого результата перед переводом заявки в статус «Завершена».
   * `CatalogService` — отвечает за выборку свободных слотов по подразделениям и ведение справочников услуг и расписания. Для UC4 контроллер проверяет сеанс заявителя и вызывает `CatalogService.getAvailableServices()`, который читает активные услуги через `CatalogRepository.findActiveServices()`. Для выбора места `CatalogService` проверяет, что выбрана активная услуга дактилоскопии и фотографирования, читает справочник подразделений, получает слоты каждого через `findFreeSlots` (флаг доступности включён, начало ещё не наступило, заявок на слот нет) и возвращает `DivisionAvailability` с названием, адресом и временем приёма.

3. **Слой доступа к данным и доменная модель (Repositories & Domain Entities)**
   * `ApplicationRepository` и `CatalogRepository` — изолируют логику работы с БД, включая транзакционную блокировку выбранного слота (`beginAndLockSlot`) и атомарное сохранение набора изменений (`save`, `commit`, `rollback`).
   * Доменные классы (`User`, `Service`, `Division`, `Slot`, `Application`, `Document`, `Review`, `Finding`, `Result`, `StatusEvent`) и перечисления (`UserRole`, `ApplicationStatus`, `EntryGoal`, `FindingAssessment`) отражают структуру сущностей из [ER-модели](er.md) и дополняют её поведением (методы смены статуса `transitionTo`, резервирования слота `reserve`, проверки готовности к завершению `canBeCompleted`).

## Реализация ключевых бизнес-правил в методах классов

* **Данные для проверки (UC13).** При открытии заявки контроллер проверяет роль через `requireOfficer` и вызывает `ApplicationService.getApplicationForReview`. Сервис загружает заявку и её вложения через `ApplicationRepository.findById`. Для UC13 эта операция загружает вместе с заявкой её актуальные вложения. Сервис возвращает `ApplicationReviewDetails` с анкетой и документами. `startReview` создаёт `Review` для заявки, если открытой проверки ещё нет и заявка подана впервые или возвращена на проверку после принятой доработки. При первой проверке заявка переходит из «Подана» в «На проверке». После принятой доработки статус уже «На проверке».
* **Допуск к визиту (UC10 и UC13).** Для заявки «На проверке» вызов `admitVisit` сохраняет решение о допуске в `Review.decision`, если все обязательные требования проверены и выполнены. Сервис одной транзакцией сохраняет решение, переводит заявку из «На проверке» в «Ожидает визита» и записывает одно событие с датой, сотрудником и комментарием «Допущен к визиту». Для карточки `getApplicantApplications` загружает решение текущей проверки, слот и подразделение вместе с заявкой владельца. В статусе «Ожидает визита» карточка показывает приглашение с адресом и временем. Проверка остаётся открытой до завершения заявки для записи предупреждения по итогам визита. `Review.decision` соответствует решению, отражённому в `REVIEW.state` ER-модели. После фиксации визита карточка показывает статус «Ожидает выдачи».
* **История статусов.** Первое событие получает `eventNumber = 1`. Каждое следующее событие, включая допуск, увеличивает номер на 1 в пределах заявки. У первого события `fromStatus` пусто. У новой проверки `Review.decision` пусто до решения сотрудника. `Review.finishedAt` заполняется при закрытии проверки. `Application.patentApplyDate` заполняется при обращении за патентом в сценарии с трудовой целью. Обновление статуса и добавление события выполняются в одной транзакции с последовательной записью переходов одной заявки.

* **История заявителя.** `ApplicationController.getMyApplications` получает `applicantId` через `SessionService.requireApplicant` и вызывает `ApplicationService.getApplicantApplications`. Сервис загружает только заявки этого владельца и их историю через `ApplicationRepository.findByApplicant`. `findByApplicant` загружает сведения для карточек и события истории по порядку `eventNumber`. Подтверждение доступно владельцу после перехода заявки в `COMPLETED`, когда у результата заполнено `issuedAt`.
* **Отметка визита и завершение (UC15 и UC16).** Для обеих операций контроллер вызывает `requireOfficer`. При UC15 сервис проверяет статус «Ожидает визита», допуск и отсутствие ранее сохранённого результата по этой заявке. Затем сохраняет `Result` с номером записи, фактической датой и сотрудником, при необходимости сохраняет предупреждение о просрочке. Одной транзакцией он сохраняет результат, предупреждение, переход в «Ожидает выдачи» и событие истории. Поле `issuedAt` остаётся пустым до UC16. При UC16 сервис проверяет статус «Ожидает выдачи», сохранённый результат и соответствие обязательных требований. Одной транзакцией он устанавливает дату выдачи результата, закрывает текущую проверку, переводит заявку в «Завершена» и сохраняет событие истории. Информационное предупреждение о просрочке допускает завершение по решению сотрудника.
* **Доработка.** Сотрудник запрашивает исправления через `requestDocuments`, если заявка находится «На проверке» и в текущей проверке есть хотя бы одно требование с оценкой «Требует исправления». Запрос закрывает эту проверку и сохраняет её замечания в истории. При повторной отправке документов заявителем сервис проверяет владельца и статус «Требует дополнения». Сервис проверяет исправленную анкету и итоговый комплект вложений, включая сохранённые документы. После успешной проверки данных он повторно определяет применимость услуги и, если она применима, пересчитывает крайний срок. Если данные некорректны или услуга неприменима, сервис объясняет причину и сохраняет прежние данные и статус. Если проверка данных успешна и услуга применима, сервис сохраняет исправления и новый срок, возвращает заявку в «На проверке» и добавляет событие истории. Сотрудник открывает новую проверку текущих данных через `startReview`. Решение о допуске и завершение опираются на оценки новой проверки.

* **Применимость и расчёт срока (`FingerprintingPolicy`)**
  * `Application.hasPreviousFingerprinting = true` означает, что заявитель ранее прошёл и дактилоскопическую регистрацию, и фотографирование на территории РФ. Значение передаётся в `evaluateApplicability` как `hasPrevPrints`. Для п. 2.2 оно не влияет на применимость услуги.
  * метод `evaluateApplicability` блокирует создание заявки при цели `WORK` (п. 2.1), если `hasPrevPrints == true`, и при цели `NON_WORK` (п. 2.2), если `stayDays <= 90`;
  * метод `calculateDeadline` для цели `WORK` возвращает дату обращения за патентом (`patentDate`), если `appliesForPatent = true` и переданная дата обращения раньше базового срока, в остальных случаях — `entryDate + 30 календарных дней` со дня въезда; для цели `NON_WORK` (> 90 дней) — `entryDate + 90 календарных дней`;
  * при бронировании сервис блокирует слот и вызывает `isSlotAfterDeadline(slotDate, calculatedDeadline)`. Если `slotDate > calculatedDeadline`, заявитель видит предупреждение `slotDeadlineWarning` и может продолжить запись. При фиксации результата сервис вызывает `checkOverdue(calculatedDeadline, procedureDate)`. Если `procedureDate > calculatedDeadline`, система сохраняет замечание `WARNING` и позволяет завершить заявку.
* **Транзакционная целостность бронирования (`Slot` и `ApplicationRepository`)**
  * при подаче заявки `ApplicationRepository.beginAndLockSlot` блокирует строку `Slot`, метод `Slot.reserve()` переводит `isAvailable` в `false`, а статический фабричный метод `Application.createNew(...)` формирует согласованный набор (`Application`, `Document`, стартовый `StatusEvent`).
* **Контроль завершённости (`Application` и `Result`):**
  * метод `Application.canBeCompleted()` проверяет статус `AWAITING_ISSUANCE` и наличие связанного объекта `Result` (с номером записи `recordNumber` и датой `procedureDate`) перед вызовом `transitionTo(COMPLETED, ...)`, гарантируя, что заявка не может быть завершена без отметки о фактическом прохождении дактилоскопии и фотографирования в отделении МВД/ПВС.

## Типы связей и согласованность с ER-моделью

* **Композиция (`*--`):** дочерние сущности жизненного цикла обращения (`Document`, `Review`, `Result`, `StatusEvent`) не существуют отдельно от `Application`, а оценки (`Finding`) принадлежат конкретной проверке `Review`. Открытая проверка создаётся методом `startReview` без единой оценки (кратность `0..*`): оценки сохраняются вызовом `saveReviewFindings`, а обязательность полного набора оценок по обязательным проверяемым требованиям подтверждается при вынесении решения методом `Review.hasAllMandatoryFindings()`. Эти записи хранятся вместе с заявкой и доступны для истории по завершённой услуге.
* **Ассоциация (`-->`):** отражает ссылки между независимыми сущностями справочников и участниками (`User` подаёт `Application`, `Division` предоставляет `Slot`, `Slot` связывается с одной `Application` с кратностью `1` к `0..1`).
* **Зависимость (`..>`):** репозитории создают и материализуют доменные объекты при чтении и записи в хранилище данных.
* **Подразделения и слоты.** В учебной модели все подразделения справочника оказывают услугу дактилоскопии и фотографирования. Для активной услуги `CatalogService` читает их через `CatalogRepository.findAllDivisions()`. Администратор создаёт слоты через `generateSlots`. `generateSlots` проверяет, что начало раньше окончания. `CatalogRepository.saveSlots` сохраняет весь набор одной транзакцией и отклоняет пересечения внутри набора и с существующими слотами того же подразделения, в том числе при параллельном сохранении. См. [ER-модель](er.md#связи-и-кратности).
* **Документы и учётные записи.** `Document.fileContent` и `mediaType` сохраняются в БД. При подаче валидатор применяет [правило обязательных вложений](use_case.md#заявитель). Для заявителя обязателен уникальный телефон, а служебный логин и хеш пароля пусты. Для сотрудника и администратора обязательны уникальный `staffLogin` и `passwordHash`, телефон для входа им не требуется. При служебном входе `SessionService` проверяет пароль по `passwordHash`.


## Основания

Формат документа (`classes.md`, ровно один блок `classDiagram` с указанием атрибутов, методов, типов связей и текстовым обоснованием) соответствует требованиям лабораторной работы № 5 курса ПИС. Состав классов, ролей, статусов и предметных правил полностью согласован с пунктами 2.1–2.2 дорожной карты, [диаграммой прецедентов](use_case.md), [ER-моделью](er.md), [системной диаграммой последовательностей](system_sequence.md) и [диаграммой последовательностей классов](class_sequence.md). Составная операция `evaluateApplicabilityAndDeadline(...)`, показанная на [диаграмме последовательностей классов](class_sequence.md), на уровне архитектуры классов детализирована в виде двух отдельных методов класса `FingerprintingPolicy`: `evaluateApplicability(...)` и `calculateDeadline(...)`.
