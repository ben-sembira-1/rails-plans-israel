import { addressFrom } from './geocode.ts';

describe('addressFrom', () => {
  it('takes the first street address, without the country', () => {
    expect(
      addressFrom([
        { formatted_address: '8G4P+2X תל אביב-יפו', types: ['plus_code'] },
        { formatted_address: 'דרך מנחם בגין 132, תל אביב-יפו, ישראל', types: ['street_address'] },
        { formatted_address: 'תל אביב-יפו, ישראל', types: ['locality'] },
      ]),
    ).toBe('דרך מנחם בגין 132, תל אביב-יפו');
  });

  it('has no address when Google has none', () => {
    expect(addressFrom([])).toBeNull();
    expect(addressFrom([{ formatted_address: '8G4P+2X', types: ['plus_code'] }])).toBeNull();
  });
});
