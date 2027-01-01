BEGIN;

--
-- Class DiaryEntry as table diary_entry
--
CREATE TABLE "diary_entry" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "at" timestamp without time zone NOT NULL,
    "kind" text NOT NULL,
    "text" text NOT NULL,
    "amount" double precision,
    "byGuardian" boolean NOT NULL DEFAULT false
);

-- Indexes
CREATE INDEX "diary_entry_household_idx" ON "diary_entry" USING btree ("householdId");

--
-- Class HomeEvent as table home_event
--
CREATE TABLE "home_event" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "at" timestamp without time zone NOT NULL,
    "name" text NOT NULL,
    "event" text NOT NULL,
    "zone" text,
    "detail" text
);

-- Indexes
CREATE INDEX "home_event_household_idx" ON "home_event" USING btree ("householdId");

--
-- Class Household as table household
--
CREATE TABLE "household" (
    "id" bigserial PRIMARY KEY,
    "tokenHash" text NOT NULL,
    "csrf" text NOT NULL,
    "createdAt" timestamp without time zone NOT NULL,
    "lastSeenAt" timestamp without time zone NOT NULL,
    "offsetMinutes" bigint NOT NULL,
    "speechMode" text NOT NULL DEFAULT 'normal'::text,
    "language" text NOT NULL DEFAULT 'english'::text,
    "liveView" boolean NOT NULL DEFAULT false,
    "nightlyOn" boolean NOT NULL DEFAULT true,
    "nightlyAt" bigint NOT NULL DEFAULT 1260,
    "layout" text
);

-- Indexes
CREATE UNIQUE INDEX "household_token_idx" ON "household" USING btree ("tokenHash");
CREATE INDEX "household_last_seen_idx" ON "household" USING btree ("lastSeenAt");

--
-- Class LayoutVersion as table layout_version
--
CREATE TABLE "layout_version" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "savedAt" timestamp without time zone NOT NULL,
    "layout" text NOT NULL
);

-- Indexes
CREATE INDEX "layout_version_household_idx" ON "layout_version" USING btree ("householdId");

--
-- Class Person as table person
--
CREATE TABLE "person" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "name" text NOT NULL,
    "relationship" text,
    "faceSamples" bigint NOT NULL,
    "portrait" bigint NOT NULL,
    "since" timestamp without time zone NOT NULL,
    "lastSeenAt" timestamp without time zone
);

-- Indexes
CREATE INDEX "person_household_idx" ON "person" USING btree ("householdId");

--
-- Class Reminder as table reminder
--
CREATE TABLE "reminder" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "task" text NOT NULL,
    "dueAt" timestamp without time zone NOT NULL,
    "daily" boolean NOT NULL,
    "state" text NOT NULL,
    "source" text NOT NULL
);

-- Indexes
CREATE INDEX "reminder_household_idx" ON "reminder" USING btree ("householdId");

--
-- Class SosAlert as table sos_alert
--
CREATE TABLE "sos_alert" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "at" timestamp without time zone NOT NULL,
    "source" text NOT NULL,
    "detail" text NOT NULL,
    "room" text,
    "hasSnapshot" boolean NOT NULL,
    "dismissedAt" timestamp without time zone
);

-- Indexes
CREATE INDEX "sos_alert_household_idx" ON "sos_alert" USING btree ("householdId");

--
-- Class Thing as table thing
--
CREATE TABLE "thing" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "name" text NOT NULL,
    "zone" text NOT NULL,
    "distFeet" double precision,
    "room" text NOT NULL,
    "lastSeenAt" timestamp without time zone NOT NULL,
    "moved" boolean NOT NULL DEFAULT false,
    "ownKind" text
);

-- Indexes
CREATE INDEX "thing_household_idx" ON "thing" USING btree ("householdId");

--
-- Class TrustedPayee as table trusted_payee
--
CREATE TABLE "trusted_payee" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "label" text NOT NULL,
    "vpa" text,
    "phone" text,
    "payeeName" text,
    "byVoice" boolean NOT NULL DEFAULT false,
    "timesPaid" bigint NOT NULL DEFAULT 0
);

-- Indexes
CREATE INDEX "trusted_payee_household_idx" ON "trusted_payee" USING btree ("householdId");

--
-- Class Visitor as table visitor
--
CREATE TABLE "visitor" (
    "id" bigserial PRIMARY KEY,
    "householdId" bigint NOT NULL,
    "number" bigint NOT NULL,
    "firstSeenAt" timestamp without time zone NOT NULL,
    "lastSeenAt" timestamp without time zone NOT NULL,
    "room" text NOT NULL,
    "portrait" bigint NOT NULL,
    "faceSamples" bigint NOT NULL,
    "sightings" bigint NOT NULL,
    "identifiedName" text,
    "looksLikeVisitor" bigint,
    "looksLikePerson" text,
    "likeness" double precision
);

-- Indexes
CREATE INDEX "visitor_household_idx" ON "visitor" USING btree ("householdId");

--
-- Class CloudStorageEntry as table serverpod_cloud_storage
--
CREATE TABLE "serverpod_cloud_storage" (
    "id" bigserial PRIMARY KEY,
    "storageId" text NOT NULL,
    "path" text NOT NULL,
    "addedTime" timestamp without time zone NOT NULL,
    "expiration" timestamp without time zone,
    "byteData" bytea NOT NULL,
    "verified" boolean NOT NULL,
    "contentType" text,
    "cacheControl" text,
    "contentDisposition" text,
    "contentEncoding" text,
    "customMetadata" text
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_cloud_storage_path_idx" ON "serverpod_cloud_storage" USING btree ("storageId", "path");
CREATE INDEX "serverpod_cloud_storage_expiration" ON "serverpod_cloud_storage" USING btree ("expiration");

--
-- Class CloudStorageDirectDownloadEntry as table serverpod_cloud_storage_direct_download
--
CREATE TABLE "serverpod_cloud_storage_direct_download" (
    "id" bigserial PRIMARY KEY,
    "storageId" text NOT NULL,
    "path" text NOT NULL,
    "expiration" timestamp without time zone NOT NULL,
    "authKey" text NOT NULL,
    "downloadFileName" text,
    "contentType" text
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_cloud_storage_direct_download_auth_key" ON "serverpod_cloud_storage_direct_download" USING btree ("authKey");
CREATE INDEX "serverpod_cloud_storage_direct_download_expiration" ON "serverpod_cloud_storage_direct_download" USING btree ("expiration");

--
-- Class CloudStorageDirectUploadEntry as table serverpod_cloud_storage_direct_upload
--
CREATE TABLE "serverpod_cloud_storage_direct_upload" (
    "id" bigserial PRIMARY KEY,
    "storageId" text NOT NULL,
    "path" text NOT NULL,
    "expiration" timestamp without time zone NOT NULL,
    "authKey" text NOT NULL,
    "maxFileSize" bigint NOT NULL DEFAULT 10485760,
    "contentLength" bigint,
    "preventOverwrite" boolean NOT NULL DEFAULT false,
    "contentType" text,
    "cacheControl" text,
    "contentDisposition" text,
    "contentEncoding" text,
    "customMetadata" text
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_cloud_storage_direct_upload_storage_path" ON "serverpod_cloud_storage_direct_upload" USING btree ("storageId", "path");

--
-- Class FutureCallEntry as table serverpod_future_call
--
CREATE TABLE "serverpod_future_call" (
    "id" bigserial PRIMARY KEY,
    "name" text NOT NULL,
    "time" timestamp without time zone NOT NULL,
    "serializedObject" text,
    "serverId" text NOT NULL,
    "identifier" text,
    "scheduling" json,
    "serializedRetryPolicy" text,
    "failedAttempts" bigint NOT NULL DEFAULT 0
);

-- Indexes
CREATE INDEX "serverpod_future_call_time_idx" ON "serverpod_future_call" USING btree ("time");
CREATE INDEX "serverpod_future_call_serverId_idx" ON "serverpod_future_call" USING btree ("serverId");
CREATE INDEX "serverpod_future_call_identifier_idx" ON "serverpod_future_call" USING btree ("identifier");

--
-- Class FutureCallClaimEntry as table serverpod_future_call_claim
--
CREATE TABLE "serverpod_future_call_claim" (
    "id" bigserial PRIMARY KEY,
    "futureCallId" bigint,
    "lastHeartbeatTime" timestamp without time zone NOT NULL
);

-- Indexes
CREATE UNIQUE INDEX "future_call_unique_idx" ON "serverpod_future_call_claim" USING btree ("futureCallId");

--
-- Class ServerHealthConnectionInfo as table serverpod_health_connection_info
--
CREATE TABLE "serverpod_health_connection_info" (
    "id" bigserial PRIMARY KEY,
    "serverId" text NOT NULL,
    "timestamp" timestamp without time zone NOT NULL,
    "active" bigint NOT NULL,
    "closing" bigint NOT NULL,
    "idle" bigint NOT NULL,
    "granularity" bigint NOT NULL
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_health_connection_info_timestamp_idx" ON "serverpod_health_connection_info" USING btree ("timestamp", "serverId", "granularity");

--
-- Class ServerHealthMetric as table serverpod_health_metric
--
CREATE TABLE "serverpod_health_metric" (
    "id" bigserial PRIMARY KEY,
    "name" text NOT NULL,
    "serverId" text NOT NULL,
    "timestamp" timestamp without time zone NOT NULL,
    "isHealthy" boolean NOT NULL,
    "value" double precision NOT NULL,
    "granularity" bigint NOT NULL
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_health_metric_timestamp_idx" ON "serverpod_health_metric" USING btree ("timestamp", "serverId", "name", "granularity");

--
-- Class LogEntry as table serverpod_log
--
CREATE TABLE "serverpod_log" (
    "id" bigserial PRIMARY KEY,
    "sessionLogId" bigint NOT NULL,
    "messageId" bigint,
    "reference" text,
    "serverId" text NOT NULL,
    "time" timestamp without time zone NOT NULL,
    "logLevel" bigint NOT NULL,
    "message" text NOT NULL,
    "error" text,
    "stackTrace" text,
    "order" bigint NOT NULL
);

-- Indexes
CREATE INDEX "serverpod_log_sessionLogId_idx" ON "serverpod_log" USING btree ("sessionLogId", "order");

--
-- Class MessageLogEntry as table serverpod_message_log
--
CREATE TABLE "serverpod_message_log" (
    "id" bigserial PRIMARY KEY,
    "sessionLogId" bigint NOT NULL,
    "serverId" text NOT NULL,
    "messageId" bigint NOT NULL,
    "endpoint" text NOT NULL,
    "messageName" text NOT NULL,
    "duration" double precision NOT NULL,
    "error" text,
    "stackTrace" text,
    "slow" boolean NOT NULL,
    "order" bigint NOT NULL
);

-- Indexes
CREATE INDEX "serverpod_message_log_sessionLogId_idx" ON "serverpod_message_log" USING btree ("sessionLogId", "order");

--
-- Class MethodInfo as table serverpod_method
--
CREATE TABLE "serverpod_method" (
    "id" bigserial PRIMARY KEY,
    "endpoint" text NOT NULL,
    "method" text NOT NULL
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_method_endpoint_method_idx" ON "serverpod_method" USING btree ("endpoint", "method");

--
-- Class DatabaseMigrationVersion as table serverpod_migrations
--
CREATE TABLE "serverpod_migrations" (
    "id" bigserial PRIMARY KEY,
    "module" text NOT NULL,
    "version" text NOT NULL,
    "timestamp" timestamp without time zone
);

-- Indexes
CREATE UNIQUE INDEX "serverpod_migrations_ids" ON "serverpod_migrations" USING btree ("module");

--
-- Class QueryLogEntry as table serverpod_query_log
--
CREATE TABLE "serverpod_query_log" (
    "id" bigserial PRIMARY KEY,
    "serverId" text NOT NULL,
    "sessionLogId" bigint NOT NULL,
    "messageId" bigint,
    "query" text NOT NULL,
    "duration" double precision NOT NULL,
    "numRows" bigint,
    "error" text,
    "stackTrace" text,
    "slow" boolean NOT NULL,
    "order" bigint NOT NULL
);

-- Indexes
CREATE INDEX "serverpod_query_log_sessionLogId_idx" ON "serverpod_query_log" USING btree ("sessionLogId", "order");

--
-- Class ReadWriteTestEntry as table serverpod_readwrite_test
--
CREATE TABLE "serverpod_readwrite_test" (
    "id" bigserial PRIMARY KEY,
    "number" bigint NOT NULL
);

--
-- Class RuntimeSettings as table serverpod_runtime_settings
--
CREATE TABLE "serverpod_runtime_settings" (
    "id" bigserial PRIMARY KEY,
    "logSettings" json NOT NULL,
    "logSettingsOverrides" json NOT NULL,
    "logServiceCalls" boolean NOT NULL,
    "logMalformedCalls" boolean NOT NULL
);

--
-- Class SessionLogEntry as table serverpod_session_log
--
CREATE TABLE "serverpod_session_log" (
    "id" bigserial PRIMARY KEY,
    "serverId" text NOT NULL,
    "time" timestamp without time zone NOT NULL,
    "module" text,
    "endpoint" text,
    "method" text,
    "duration" double precision,
    "numQueries" bigint,
    "slow" boolean,
    "error" text,
    "stackTrace" text,
    "authenticatedUserId" bigint,
    "userId" text,
    "isOpen" boolean,
    "touched" timestamp without time zone NOT NULL
);

-- Indexes
CREATE INDEX "serverpod_session_log_serverid_idx" ON "serverpod_session_log" USING btree ("serverId");
CREATE INDEX "serverpod_session_log_time_idx" ON "serverpod_session_log" USING btree ("time");
CREATE INDEX "serverpod_session_log_touched_idx" ON "serverpod_session_log" USING btree ("touched");
CREATE INDEX "serverpod_session_log_isopen_idx" ON "serverpod_session_log" USING btree ("isOpen");

--
-- Foreign relations for "diary_entry" table
--
ALTER TABLE ONLY "diary_entry"
    ADD CONSTRAINT "diary_entry_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "home_event" table
--
ALTER TABLE ONLY "home_event"
    ADD CONSTRAINT "home_event_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "layout_version" table
--
ALTER TABLE ONLY "layout_version"
    ADD CONSTRAINT "layout_version_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "person" table
--
ALTER TABLE ONLY "person"
    ADD CONSTRAINT "person_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "reminder" table
--
ALTER TABLE ONLY "reminder"
    ADD CONSTRAINT "reminder_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "sos_alert" table
--
ALTER TABLE ONLY "sos_alert"
    ADD CONSTRAINT "sos_alert_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "thing" table
--
ALTER TABLE ONLY "thing"
    ADD CONSTRAINT "thing_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "trusted_payee" table
--
ALTER TABLE ONLY "trusted_payee"
    ADD CONSTRAINT "trusted_payee_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "visitor" table
--
ALTER TABLE ONLY "visitor"
    ADD CONSTRAINT "visitor_fk_0"
    FOREIGN KEY("householdId")
    REFERENCES "household"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "serverpod_future_call_claim" table
--
ALTER TABLE ONLY "serverpod_future_call_claim"
    ADD CONSTRAINT "serverpod_future_call_claim_fk_0"
    FOREIGN KEY("futureCallId")
    REFERENCES "serverpod_future_call"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "serverpod_log" table
--
ALTER TABLE ONLY "serverpod_log"
    ADD CONSTRAINT "serverpod_log_fk_0"
    FOREIGN KEY("sessionLogId")
    REFERENCES "serverpod_session_log"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "serverpod_message_log" table
--
ALTER TABLE ONLY "serverpod_message_log"
    ADD CONSTRAINT "serverpod_message_log_fk_0"
    FOREIGN KEY("sessionLogId")
    REFERENCES "serverpod_session_log"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;

--
-- Foreign relations for "serverpod_query_log" table
--
ALTER TABLE ONLY "serverpod_query_log"
    ADD CONSTRAINT "serverpod_query_log_fk_0"
    FOREIGN KEY("sessionLogId")
    REFERENCES "serverpod_session_log"("id")
    ON DELETE CASCADE
    ON UPDATE NO ACTION;


--
-- MIGRATION VERSION FOR sense_online
--
INSERT INTO "serverpod_migrations" ("module", "version", "timestamp")
    VALUES ('sense_online', '20270101163940866', now())
    ON CONFLICT ("module")
    DO UPDATE SET "version" = '20270101163940866', "timestamp" = now();

--
-- MIGRATION VERSION FOR serverpod
--
INSERT INTO "serverpod_migrations" ("module", "version", "timestamp")
    VALUES ('serverpod', '20261016112037532', now())
    ON CONFLICT ("module")
    DO UPDATE SET "version" = '20261016112037532', "timestamp" = now();


COMMIT;
