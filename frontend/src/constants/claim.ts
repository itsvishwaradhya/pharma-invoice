import type { Hospital } from '../types/claim'

export const ALLOWED_EXTENSIONS = new Set([
  'pdf',
  'png',
  'jpg',
  'jpeg',
  'csv',
  'xlsx',
  'xls',
  'txt',
])

export const MAX_FILE_SIZE = 10 * 1024 * 1024
export const MAX_INVOICES = 50
export const MAX_AMOUNT = 10_000_000
export const ITEM_PAGE_SIZE = 10
export const MAX_PERIOD_DAYS = 366

export const HOSPITALS: Hospital[] = [
  { id: 'apollo', name: 'Apollo Hospitals' },
  { id: 'fortis', name: 'Fortis Healthcare' },
  { id: 'manipal', name: 'Manipal Hospitals' },
  { id: 'max', name: 'Max Super Speciality Hospital' },
  { id: 'narayana', name: 'Narayana Health' },
  { id: 'aster', name: 'Aster CMI Hospital' },
]

export const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

export const SHORT_MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
]
