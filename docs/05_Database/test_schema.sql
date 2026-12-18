\set ON_ERROR_STOP 1
\set QUIET 1
CREATE SCHEMA test;
GRANT USAGE ON SCHEMA test TO app_rw;
CREATE TABLE test.results (n serial, name text, ok boolean, detail text);
GRANT ALL ON test.results TO app_rw; GRANT ALL ON SEQUENCE test.results_n_seq TO app_rw;

CREATE FUNCTION test.check_eq(name text, got bigint, want bigint) RETURNS void LANGUAGE sql AS
$$ INSERT INTO test.results(name, ok, detail) VALUES (name, got = want, format('got %s want %s', got, want)) $$;

CREATE FUNCTION test.expect_error(name text, stmt text, want text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  EXECUTE stmt;
  INSERT INTO test.results(name, ok, detail) VALUES (name, false, 'statement succeeded');
EXCEPTION WHEN OTHERS THEN
  INSERT INTO test.results(name, ok, detail) VALUES (name, SQLSTATE = want, SQLSTATE || ' ' || SQLERRM);
END $$;

CREATE FUNCTION test.expect_ok(name text, stmt text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  EXECUTE stmt;
  INSERT INTO test.results(name, ok, detail) VALUES (name, true, 'ok');
EXCEPTION WHEN OTHERS THEN
  INSERT INTO test.results(name, ok, detail) VALUES (name, false, SQLSTATE || ' ' || SQLERRM);
END $$;

-- seed two tenants as the owner
INSERT INTO tenants(id,slug,name) VALUES
 ('a0000000-0000-0000-0000-000000000000','sreerudra','Sreerudra'),
 ('b0000000-0000-0000-0000-000000000000','other','Other Hospital');
INSERT INTO branches(id,tenant_id,name) VALUES
 ('a1000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','Alappuzha'),
 ('b1000000-0000-0000-0000-000000000000','b0000000-0000-0000-0000-000000000000','Other Branch');
INSERT INTO app_users(id,tenant_id,name,email) VALUES
 ('a2000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','Front A','a@x.test'),
 ('b2000000-0000-0000-0000-000000000000','b0000000-0000-0000-0000-000000000000','Front B','b@x.test');
INSERT INTO contacts(id,tenant_id,phone_e164) VALUES
 ('a3000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','+919800000001'),
 ('a3000000-0000-0000-0000-000000000002','a0000000-0000-0000-0000-000000000000','+971500000002'),
 ('b3000000-0000-0000-0000-000000000000','b0000000-0000-0000-0000-000000000000','+919800000001');
INSERT INTO leads(id,tenant_id,contact_id,branch_id,source,owner_id,next_action,next_action_due) VALUES
 ('a4000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','a3000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','meta','a2000000-0000-0000-0000-000000000000','Call',now()),
 ('b4000000-0000-0000-0000-000000000000','b0000000-0000-0000-0000-000000000000','b3000000-0000-0000-0000-000000000000','b1000000-0000-0000-0000-000000000000','meta','b2000000-0000-0000-0000-000000000000','Call',now());
INSERT INTO doctors(id,tenant_id,name) VALUES ('a5000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','Dr Test');
INSERT INTO voices(id,tenant_id,name,kind,status,is_default) VALUES ('a6000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','Default','library','ready',true);

SET ROLE app_rw;
BEGIN;
SELECT set_config('app.tenant_id','a0000000-0000-0000-0000-000000000000',true);
SELECT test.check_eq('tenant A sees only its own lead', (SELECT count(*) FROM leads), 1);
SELECT test.check_eq('tenant A sees only itself in tenants', (SELECT count(*) FROM tenants), 1);
SELECT test.expect_error('cross-tenant insert blocked',
 $q$INSERT INTO contacts(tenant_id,phone_e164) VALUES ('b0000000-0000-0000-0000-000000000000','+919811111111')$q$, '42501');
SELECT test.expect_error('reference to another tenant branch blocked',
 $q$INSERT INTO leads(tenant_id,contact_id,branch_id,source,owner_id,next_action,next_action_due)
    VALUES ('a0000000-0000-0000-0000-000000000000','a3000000-0000-0000-0000-000000000002','b1000000-0000-0000-0000-000000000000','call','a2000000-0000-0000-0000-000000000000','Call',now())$q$, '23503');
SELECT test.expect_error('open lead needs owner and next action',
 $q$INSERT INTO leads(tenant_id,contact_id,branch_id,source) VALUES ('a0000000-0000-0000-0000-000000000000','a3000000-0000-0000-0000-000000000002','a1000000-0000-0000-0000-000000000000','call')$q$, '23514');
SELECT test.expect_error('lost lead needs a reason',
 $q$UPDATE leads SET stage='lost' WHERE id='a4000000-0000-0000-0000-000000000000'$q$, '23514');
SELECT test.expect_error('one open lead per contact',
 $q$INSERT INTO leads(tenant_id,contact_id,branch_id,source,owner_id,next_action,next_action_due)
    VALUES ('a0000000-0000-0000-0000-000000000000','a3000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','call','a2000000-0000-0000-0000-000000000000','Call',now())$q$, '23505');
SELECT test.expect_ok('first booking',
 $q$INSERT INTO appointments(id,tenant_id,branch_id,doctor_id,lead_id,kind,starts_at,ends_at,status,booked_via)
    VALUES ('a7000000-0000-0000-0000-000000000000','a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a5000000-0000-0000-0000-000000000000','a4000000-0000-0000-0000-000000000000','op','2027-01-05 10:00+05:30','2027-01-05 10:20+05:30','confirmed','staff')$q$);
SELECT test.expect_error('overlapping booking blocked',
 $q$INSERT INTO appointments(tenant_id,branch_id,doctor_id,lead_id,kind,starts_at,ends_at,status,hold_expires_at,booked_via)
    VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a5000000-0000-0000-0000-000000000000','a4000000-0000-0000-0000-000000000000','op','2027-01-05 10:10+05:30','2027-01-05 10:30+05:30','held',now()+interval '30 min','ai_call')$q$, '23P01');
SELECT test.expect_ok('back-to-back slot allowed',
 $q$INSERT INTO appointments(tenant_id,branch_id,doctor_id,lead_id,kind,starts_at,ends_at,status,booked_via)
    VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a5000000-0000-0000-0000-000000000000','a4000000-0000-0000-0000-000000000000','op','2027-01-05 10:20+05:30','2027-01-05 10:40+05:30','confirmed','staff')$q$);
SELECT test.expect_ok('second seat allowed for capacity 2',
 $q$INSERT INTO appointments(tenant_id,branch_id,doctor_id,lead_id,kind,starts_at,ends_at,seat,status,booked_via)
    VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a5000000-0000-0000-0000-000000000000','a4000000-0000-0000-0000-000000000000','op','2027-01-05 10:00+05:30','2027-01-05 10:20+05:30',2,'confirmed','staff')$q$);
UPDATE appointments SET status='cancelled', cancel_reason='TIMING' WHERE id='a7000000-0000-0000-0000-000000000000';
SELECT test.expect_ok('cancelled slot can be rebooked',
 $q$INSERT INTO appointments(tenant_id,branch_id,doctor_id,lead_id,kind,starts_at,ends_at,status,booked_via)
    VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a5000000-0000-0000-0000-000000000000','a4000000-0000-0000-0000-000000000000','op','2027-01-05 10:00+05:30','2027-01-05 10:20+05:30','confirmed','whatsapp')$q$);
SELECT test.expect_error('staff routing needs a front desk number',
 $q$INSERT INTO call_routing_rules(tenant_id,branch_id,day_of_week,starts,ends,mode) VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000',1,'09:00','17:00','staff_first')$q$, '23514');
SELECT test.expect_ok('activate a voice',
 $q$INSERT INTO voice_assignments(tenant_id,branch_id,voice_id,activated_by) VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a6000000-0000-0000-0000-000000000000','a2000000-0000-0000-0000-000000000000')$q$);
SELECT test.expect_error('only one active voice per branch',
 $q$INSERT INTO voice_assignments(tenant_id,branch_id,voice_id,activated_by) VALUES ('a0000000-0000-0000-0000-000000000000','a1000000-0000-0000-0000-000000000000','a6000000-0000-0000-0000-000000000000','a2000000-0000-0000-0000-000000000000')$q$, '23505');
INSERT INTO audit_log(tenant_id,action,entity) VALUES ('a0000000-0000-0000-0000-000000000000','test','lead');
SELECT test.expect_error('audit log cannot be edited', $q$UPDATE audit_log SET action='x'$q$, '42501');
SELECT test.expect_error('app role cannot delete leads', $q$DELETE FROM leads$q$, '42501');
COMMIT;

-- same connection, no tenant context: must return nothing and must not error
BEGIN;
SELECT test.check_eq('no tenant context returns no rows', (SELECT count(*) FROM leads), 0);
COMMIT;
BEGIN;
SELECT set_config('app.tenant_id','b0000000-0000-0000-0000-000000000000',true);
SELECT test.check_eq('tenant B sees only its own lead', (SELECT count(*) FROM leads), 1);
SELECT test.check_eq('tenant B sees none of tenant A appointments', (SELECT count(*) FROM appointments), 0);
COMMIT;
RESET ROLE;

SET ROLE app_ingest;
INSERT INTO webhook_events(provider,external_id,payload) VALUES ('razorpay','evt_1','{}') ON CONFLICT DO NOTHING;
INSERT INTO webhook_events(provider,external_id,payload) VALUES ('razorpay','evt_1','{}') ON CONFLICT DO NOTHING;
RESET ROLE;
SELECT test.check_eq('repeated webhook stored once', (SELECT count(*) FROM webhook_events), 1);

\pset footer off
SELECT n, CASE WHEN ok THEN 'PASS' ELSE 'FAIL' END AS result, name, CASE WHEN ok THEN '' ELSE detail END AS detail FROM test.results ORDER BY n;
SELECT count(*) FILTER (WHERE ok) AS passed, count(*) FILTER (WHERE NOT ok) AS failed FROM test.results;
