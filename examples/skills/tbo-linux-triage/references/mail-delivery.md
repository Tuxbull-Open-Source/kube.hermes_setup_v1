# Trace mail delivery across services

Work read-only within the approved window and systems. Access to central logs does not authorize access to a gateway, mailbox or map. Filter locally before returning evidence. Omit addresses, bodies, subjects, headers, credentials and unrelated activity.

1. Establish the envelope recipient, approximate time and zone, route and client. A self-send can bypass the external gateway. Verify actual log destinations and rotation coverage on each hop. Normalize times to UTC; narrow ambiguous matches with a message identifier privately.
2. Check the inbound RCPT decision for the actual recipient. A refusal during recipient validation means that attempt was not accepted. An address-verification probe may end before DATA. A downstream sender-domain refusal can surface as an upstream unverified-recipient error. Require the nested SMTP response and correlated probe, not just timestamps. Count attempts, not distinct messages. Temporary refusal allows retries but does not guarantee them.
3. Follow the host-local queue ID through each handoff. A filter may reinject with a new ID; link the two using the recorded queue response, recipient and message identifier. A successful transfer to the filter is not final delivery. A local queue lookup must distinguish an empty result from a failed query.
4. Check LDA, LMTP or Sieve records for actual storage and destination folder. Only then consider IMAP moves, flags and expunges. UIDs are mailbox-local. Expunge from the inbox alone proves neither permanent loss nor who initiated it.
5. For probe failures compare the effective probe sender, receiving policy and resolver answers for A, AAAA and MX. Separate DNS negative TTL, address verification cache refresh and external sender retry timing. An old cached verdict may outlive DNS recovery. Do not infer a new probe from a repeated refusal or weaken checks to test a theory.

Verify recovery with an existing or separately authorized external attempt, tracing the same message from acceptance to mailbox storage. Name any unverified hop. Do not generate mail, force retries, flush caches or change restrictions under diagnostic authority.
