-- a copy of the database must neither send invoices to an AI service nor use its budget
UPDATE krafikov_ai_connection
   SET active = false
 WHERE provider != 'scripted';
DELETE FROM ir_config_parameter
 WHERE key LIKE 'krafikov_ai_model_connector.api_key.%';
