create or replace TABLE ONTOLOGY_DEMO.GAME_CATALOG.POINT_OF_VIEW (
	POV_CODE VARCHAR(16777216) NOT NULL,
	POV_LABEL VARCHAR(16777216) NOT NULL,
	primary key (POV_CODE)
)COMMENT='Lookup of GAMES.POV point-of-view codes and their labels. NULL POV means not recorded.'
;
INSERT INTO ONTOLOGY_DEMO.GAME_CATALOG.POINT_OF_VIEW (POV_CODE, POV_LABEL) VALUES
	('1P', 'First person'),
	('3P', 'Third person');
