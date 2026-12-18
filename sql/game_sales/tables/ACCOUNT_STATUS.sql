create or replace TABLE ONTOLOGY_DEMO.GAME_SALES.ACCOUNT_STATUS (
	STATUS_CODE VARCHAR(1) NOT NULL,
	STATUS_LABEL VARCHAR(16777216) NOT NULL,
	STATUS_DESCRIPTION VARCHAR(16777216),
	primary key (STATUS_CODE)
)COMMENT='Lookup of CUSTOMER_ACCOUNTS.STATUS codes and their labels.'
;
INSERT INTO ONTOLOGY_DEMO.GAME_SALES.ACCOUNT_STATUS (STATUS_CODE, STATUS_LABEL, STATUS_DESCRIPTION) VALUES
	('A', 'Active', 'Account in good standing; can buy and hold subscriptions.'),
	('S', 'Suspended', 'Account temporarily blocked from purchases.'),
	('C', 'Closed', 'Account closed by the customer or the platform.');
