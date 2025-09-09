/** @type {import('@hey-api/openapi-ts').UserConfig} */
export default {
  input: 'http://localhost:8000/openapi.json',
  output: {
    path: 'src/client',
    clean: true,
  },
  plugins: [
    '@hey-api/typescript',
    {
      name: '@hey-api/client-fetch',
      runtimeConfigPath: '../hey-api.ts',
    },
    {
      name: '@tanstack/react-query',
      queryOptions: true,
      queryKeys: true,
      mutationOptions: true,
      infiniteQueryOptions: true,
      infiniteQueryKeys: true,
    },
  ],
};


