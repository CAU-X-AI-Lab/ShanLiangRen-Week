`nhanes_adults.json`: 100 adults from the National Health and Nutrition Examination Survey (NHANES) 2009-2010 and
2011-2012 of the U.S. National Center for Health Statistics, a public-domain survey. Read from the table `NHANESraw` of the R
package NHANES 2.1.4 (CRAN).

Drawn with seed 2027 and probabilities proportional to the examination weight (`WTMEC2YR`), before any plan was made, from
the 8,774 people aged 18 to 70 with measured height and weight and an answer on physical activity, without diagnosed
diabetes and not known or suspected to be pregnant. One person with a body mass index above 50 was refused by the profile check and drawn again.

Sex, age, height and weight are those of the survey; no identifier is kept. For all 100 people they agree with the original
files of the National Center for Health Statistics (demographics, body measures, physical activity, diabetes). The rest was set by rule: goal `weight_loss` from a body mass
index of 25, otherwise `maintain`; activity 1.6 for people who report moderate or vigorous sports, otherwise 1.4; template `US-DGA`;
no exclusions.
