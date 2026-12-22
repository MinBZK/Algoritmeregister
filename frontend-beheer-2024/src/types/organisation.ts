import type { components } from '.'
import { FastApiResponse } from '.'

export type OrgType = components['schemas']['OrgType']

export const OrgType = {
  adviescollege: 'adviescollege',
  agentschap: 'agentschap',
  brandweer: 'brandweer',
  caribisch_openbaar_lichaam: 'caribisch_openbaar_lichaam',
  gemeenschappelijke_regeling: 'gemeenschappelijke_regeling',
  gemeente: 'gemeente',
  grensoverschrijdend_gemeenschappelijke_regeling:
    'grensoverschrijdend_gemeenschappelijke_regeling',
  grensoverschrijdend_regionaal_samenwerkingsorgaan:
    'grensoverschrijdend_regionaal_samenwerkingsorgaan',
  hoog_college_van_staat: 'hoog_college_van_staat',
  inspectie: 'inspectie',
  interdepartementale_commissie: 'interdepartementale_commissie',
  kabinet_van_de_koning: 'kabinet_van_de_koning',
  koepelorganisatie: 'koepelorganisatie',
  ministerie: 'ministerie',
  omgevingsdienst: 'omgevingsdienst',
  openbaar_lichaam_voor_beroep_en_bedrijf:
    'openbaar_lichaam_voor_beroep_en_bedrijf',
  organisatie_met_overheidsbemoeienis: 'organisatie_met_overheidsbemoeienis',
  organisatieonderdeel: 'organisatieonderdeel',
  politie: 'politie',
  provinciale_rekenkamer: 'provinciale_rekenkamer',
  provincie: 'provincie',
  regionaal_samenwerkingsverband: 'regionaal_samenwerkingsverband',
  rechtspraak: 'rechtspraak',
  regionaal_samenwerkingsorgaan: 'regionaal_samenwerkingsorgaan',
  veiligheidsregio: 'veiligheidsregio',
  waterschap: 'waterschap',
  ggdregio: 'ggdregio',
  zelfstandig_bestuursorgaan: 'zelfstandig_bestuursorgaan',
  overig: 'overig',
} as const

export const orgTypeNLDLabels: Record<OrgType, string> = {
  [OrgType.adviescollege]: 'Adviescollege',
  [OrgType.agentschap]: 'Agentschap',
  [OrgType.brandweer]: 'Brandweer',
  [OrgType.caribisch_openbaar_lichaam]: 'Caribisch openbaar lichaam',
  [OrgType.gemeenschappelijke_regeling]: 'Gemeenschappelijke regeling',
  [OrgType.gemeente]: 'Gemeente',
  [OrgType.grensoverschrijdend_gemeenschappelijke_regeling]:
    'Grensoverschrijdende gemeenschappelijke regeling',
  [OrgType.grensoverschrijdend_regionaal_samenwerkingsorgaan]:
    'Grensoverschrijdend regionaal samenwerkingsorgaan',
  [OrgType.hoog_college_van_staat]: 'Hoog College van Staat',
  [OrgType.inspectie]: 'Inspectie',
  [OrgType.interdepartementale_commissie]: 'Interdepartementale commissie',
  [OrgType.kabinet_van_de_koning]: 'Kabinet van de Koning',
  [OrgType.koepelorganisatie]: 'Koepelorganisatie',
  [OrgType.ministerie]: 'Ministerie',
  [OrgType.omgevingsdienst]: 'Omgevingsdienst',
  [OrgType.openbaar_lichaam_voor_beroep_en_bedrijf]:
    'Openbaar lichaam voor beroep en bedrijf',
  [OrgType.organisatie_met_overheidsbemoeienis]:
    'Organisatie met overheidsbemoeienis',
  [OrgType.organisatieonderdeel]: 'Organisatieonderdeel',
  [OrgType.politie]: 'Politie',
  [OrgType.provinciale_rekenkamer]: 'Provinciale rekenkamer',
  [OrgType.provincie]: 'Provincie',
  [OrgType.regionaal_samenwerkingsverband]: 'Regionaal samenwerkingsverband',
  [OrgType.rechtspraak]: 'Rechtspraak',
  [OrgType.regionaal_samenwerkingsorgaan]: 'Regionaal samenwerkingsorgaan',
  [OrgType.veiligheidsregio]: 'Veiligheidsregio',
  [OrgType.waterschap]: 'Waterschap',
  [OrgType.ggdregio]: 'GGD-regio',
  [OrgType.zelfstandig_bestuursorgaan]: 'Zelfstandig bestuursorgaan',
  [OrgType.overig]: 'Overig',
}

export type OrganisationUpdate = components['schemas']['OrganisationConfigIn']

export type Organisation = components['schemas']['OrganisationConfig']

export interface OrganisationsResponse extends FastApiResponse {
  data: {
    organisations: Organisation[]
    count: number
  }
}

export interface CreateOrganisationResponse extends FastApiResponse {
  data: Organisation
}

export interface UpdateOrganisationResponse extends FastApiResponse {
  data: Organisation
}

export interface UpdateOptInResponse extends FastApiResponse {
  data: Organisation
}

export interface DeleteOrganisationResponse extends FastApiResponse {
  data: null
}

export interface GetAltOrganisationNames extends FastApiResponse {
  data: string[]
}
