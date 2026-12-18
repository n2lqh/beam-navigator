-- Contact rating (owner, 2026-12-17; decision 52): the operator's power, antenna gain and
-- feed-line loss per band, and an optional far-end power and gain per operator profile.
-- NULL power or gain: the band is not rated. NULL feed-line loss: 0 dB. NULL far-end
-- power or gain: the far end is equipped like the operator on each band.

ALTER TABLE antenna ADD COLUMN power_w REAL;
ALTER TABLE antenna ADD COLUMN gain_dbi REAL;
ALTER TABLE antenna ADD COLUMN feedline_db REAL;
ALTER TABLE operator_profile ADD COLUMN far_end_power_w REAL;
ALTER TABLE operator_profile ADD COLUMN far_end_gain_dbi REAL;
