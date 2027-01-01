-- a copy of the database must never pay anybody
UPDATE res_company
   SET krafikov_nowpayments_mode = 'simulation'
 WHERE krafikov_nowpayments_mode = 'live';
DELETE FROM ir_config_parameter
 WHERE key LIKE 'krafikov_nowpayments.%';
UPDATE krafikov_stablecoin_payout
   SET state = 'cancelled', note = 'Cancelled in a neutralized copy of the database.'
 WHERE state NOT IN ('finished', 'rejected', 'cancelled');
