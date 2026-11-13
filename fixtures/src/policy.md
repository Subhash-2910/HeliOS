Customer Data Handling Policy v1.2
1. A customer is unique by email address, compared case-insensitively.
2. When duplicates exist, keep the earliest record and remove later ones.
3. Never delete a customer record that has orders. Merge instead.
4. Bulk changes affecting more than 1% of a table need written approval.
5. PAN, phone and email are personal data under the DPDP Act and must not
   be sent to external services in clear text.
6. Schema changes (DROP, TRUNCATE, ALTER) always need DBA approval.
