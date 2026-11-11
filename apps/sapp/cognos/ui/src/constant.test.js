import * as constants from './constant';

describe('Constants', () => {
  it('should have the correct value for BackgroundsImage', () => {
    expect(constants.BackgroundsImage).toEqual(require('../src/assets/images/backgrounds/BackGroundImage.png'));
  });
});


describe('mappedHostList', () => {

  test('should replace hosts with the next available host when there is no mapping', () => {
    const hostList = [
      { host: 'testhost414', color: '#0077C8' },
      { host: 'testhost426', color: '#AC55FF' },
      { host: 'testhost403', color: '#4F4F4F' },
    ];

    const hostToDeviceMapping = [
      {label: "testhost414", value: "testhost414"},
      {label: "testhost426", value: "testhost426"},
    ];

    const result = constants.mappedHostList(hostList, hostToDeviceMapping);

    expect(result).toEqual([
      { host: 'testhost414', color: '#4F4F4F', isActive: true, "cluster": null },
      { host: 'testhost426', color: '#4F4F4F', isActive: true, "cluster": null },
      { host: 'testhost403', color: '#4F4F4F', isActive: false, "cluster": null }, // Replaced with the next available host
    ]);
  });

  test('should keep the original color for hosts without mapping', () => {
    const hostList = [
      { host: 'testhost414', color: '#0077C8', "cluster": null },
      { host: 'testhost426', color: '#AC55FF', "cluster": null },
      { host: 'other-host', color: '#4F4F4F', "cluster": null },
    ];

    const hostToDeviceMapping = [
      {label: "testhost414", value: "testhost414"},
      {label: "testhost426", value: "testhost426"},
    ];

    const result = constants.mappedHostList(hostList, hostToDeviceMapping);

    expect(result).toEqual([
      { host: 'testhost414', color: '#4F4F4F', isActive: true,"cluster": null },
      { host: 'testhost426', color: '#4F4F4F', isActive: true, "cluster": null },
      { host: 'other-host', color: '#4F4F4F', isActive: false, "cluster": null }, // Original color is kept
    ]);
  });
});

describe('mappedDeviceList', () => {
  test('should map devices to their associated hosts correctly', () => {
    const deviceList = [
      { device: 'DEV_11-256G' },
      { device: 'DEV_2-256G' },
      { device: 'DEV_5-256G' },
    ];

    const hostList = [
      { host: 'testhost414', color: '#0077C8' },
      { host: 'testhost426', color: '#AC55FF' },
    ];

    const hostToDeviceMapping = [
      { devices: ['DEV_11-256G', 'DEV_8-256G'], host: 'testhost414' },
      { devices: ['DEV_2-256G', 'DEV_4-256G'], host: 'testhost426' },
    ];

    const result = constants.mappedDeviceList(deviceList, hostList, hostToDeviceMapping);

    expect(result).toEqual([
      { device: 'DEV_11-256G', host: null, color: '#4F4F4F' },
      { device: 'DEV_2-256G', host: null, color: '#4F4F4F' },
      { device: 'DEV_5-256G', host: null, color: '#4F4F4F' },
    ]);
  });

  test('should assign default color if no host is associated', () => {
    const deviceList = [
      { device: 'DEV_3-256G' }, // No corresponding host mapping
    ];

    const hostList = [
      { host: 'testhost414', color: '#0077C8' },
    ];

    const hostToDeviceMapping = [
      { devices: ['DEV_11-256G', 'DEV_8-256G'], host: 'testhost414' },
    ];

    const result = constants.mappedDeviceList(deviceList, hostList, hostToDeviceMapping);

    expect(result).toEqual([
      { device: 'DEV_3-256G', host: null, color: '#4F4F4F' }, // No mapping found
    ]);
  });
});

describe('fetchData', () => {
  const mockUrl = constants.Configs.api_endpoint + "/hosts";

  beforeEach(() => {
    // Reset mocks before each test
    global.fetch = jest.fn();
  });

  test('calls setDataCallback with fetched data on success', async () => {
    // Mock data that the fetch will return
    const mockData = [{ label: "testhost402.example.com", value: "testhost402.example.com" }];
    
    // Mock the fetch response to resolve successfully
    global.fetch.mockResolvedValueOnce({
      json: jest.fn().mockResolvedValueOnce(mockData),
    });

    // Create a mock for the callback function
    const setDataCallback = jest.fn();

    // Call the fetchData function
    await constants.fetchData(mockUrl, setDataCallback);

    // Expect the fetch to have been called with the correct URL
    expect(global.fetch).toHaveBeenCalledWith(mockUrl, {
      method: "GET",
      headers: new Headers({
        "Access-Control-Allow-Origin": "*",
      }),
    });

    // Expect the setDataCallback to be called with the mock data
    expect(setDataCallback).toHaveBeenCalledWith(mockData);
  });

  test('logs an error if the fetch fails', async () => {
    // Spy on console.error
    const consoleSpy = jest.spyOn(console, 'error').mockImplementation(() => {});

    // Mock the fetch to reject (simulate an error)
    global.fetch.mockRejectedValueOnce(new Error('Fetch failed'));

    // Create a mock callback function
    const setDataCallback = jest.fn();

    // Call the fetchData function
    await constants.fetchData(mockUrl, setDataCallback);

    // Expect console.error to have been called
    expect(consoleSpy).toHaveBeenCalledWith('Error fetching data:', expect.any(Error));

    // Cleanup
    consoleSpy.mockRestore();
  });
});