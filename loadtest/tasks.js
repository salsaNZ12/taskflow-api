// Load test of the everyday task workflow: list, create, read, update. See loadtest/README.md.
import { check, fail, sleep } from 'k6';
import http from 'k6/http';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';
const PASSWORD = 'load-test-password';

export const options = {
  stages: [
    { duration: '30s', target: 20 }, // ramp up to 20 virtual users
    { duration: '2m', target: 20 }, // hold
    { duration: '15s', target: 0 }, // ramp down
  ],
  // Targets chosen before measuring. k6 marks the run as failed when one is missed.
  thresholds: {
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
    'http_req_duration{name:list tasks}': ['p(95)<500'],
    'http_req_duration{name:create task}': ['p(95)<500'],
    'http_req_duration{name:read task}': ['p(95)<500'],
    'http_req_duration{name:update task}': ['p(95)<500'],
  },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
};

function params(name, token) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  return { headers, tags: { name } };
}

// Runs once: a fresh organization, its admin and one project.
export function setup() {
  const email = `load-${Date.now()}@example.com`;
  const registration = {
    organization_name: 'Load Test',
    full_name: 'Load Tester',
    email,
    password: PASSWORD,
  };
  const registered = http.post(
    `${BASE_URL}/auth/register`,
    JSON.stringify(registration),
    params('setup'),
  );
  if (registered.status !== 201) fail(`register: ${registered.status} ${registered.body}`);

  const login = http.post(`${BASE_URL}/auth/login`, { username: email, password: PASSWORD });
  if (login.status !== 200) fail(`login: ${login.status} ${login.body}`);
  const token = login.json('access_token'); // valid 15 minutes, longer than the test

  const project = http.post(
    `${BASE_URL}/projects`,
    JSON.stringify({ name: 'Load test project' }),
    params('setup', token),
  );
  if (project.status !== 201) fail(`project: ${project.status} ${project.body}`);
  return { token, projectId: project.json('id') };
}

export default function ({ token, projectId }) {
  const tasksUrl = `${BASE_URL}/projects/${projectId}/tasks`;

  const list = http.get(`${tasksUrl}?limit=20`, params('list tasks', token));
  check(list, { 'list is 200': (r) => r.status === 200 });

  const created = http.post(
    tasksUrl,
    JSON.stringify({ title: 'Load test task' }),
    params('create task', token),
  );
  if (!check(created, { 'create is 201': (r) => r.status === 201 })) {
    sleep(1);
    return;
  }
  const taskUrl = `${BASE_URL}/tasks/${created.json('id')}`;

  const read = http.get(taskUrl, params('read task', token));
  check(read, { 'read is 200': (r) => r.status === 200 });

  const updated = http.patch(
    taskUrl,
    JSON.stringify({ status: 'done', version: created.json('version') }),
    params('update task', token),
  );
  check(updated, { 'update is 200': (r) => r.status === 200 });

  sleep(1); // think time between iterations
}
