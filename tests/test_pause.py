import os
import queue
import unittest

from process_pause import PauseController, run_guardian


class FakeProcessAPI:
    def __init__(self):
        self.calls = []
        self.owner_alive = True
        self.target_alive = True
        self.fail_suspend = False

    def open(self, pid, **kwargs):
        return 'owner' if pid == 10 else 'target'

    def alive(self, handle):
        return self.owner_alive if handle == 'owner' else self.target_alive

    def started(self, handle):
        return 123456

    def check_target(self, pid, handle):
        return 'game.exe'

    def suspend(self, handle):
        if self.fail_suspend:
            raise OSError('Access denied')
        self.calls.append(('suspend', handle))

    def resume(self, handle):
        self.calls.append(('resume', handle))

    def close(self, handle):
        self.calls.append(('close', handle))


class GuardianTests(unittest.TestCase):
    def run_commands(self, commands, api=None, on_event=None, expected_start=123456):
        api = api or FakeProcessAPI()
        events = []
        q = queue.Queue()
        for command in commands:
            q.put(command)
        def emit(event, **fields):
            events.append(event)
            if on_event:
                on_event(event, api)
        run_guardian(10, 20, expected_start, api=api, commands=q, emit=emit)
        return api, events

    def test_toggle_balances_suspend_count_once(self):
        api, events = self.run_commands(['suspend', 'resume'])
        self.assertEqual(api.calls[:2], [('suspend', 'target'), ('resume', 'target')])
        self.assertEqual(events, ['ready', 'paused', 'resumed'])

    def test_pipe_closure_restores_the_process(self):
        api, events = self.run_commands(['suspend', None])
        self.assertEqual(sum(c[0] == 'resume' for c in api.calls), 1)
        self.assertEqual(events[-1], 'resumed')

    def test_owner_crash_restores_the_process(self):
        def on_event(event, api):
            if event == 'paused':
                api.owner_alive = False
        api, _ = self.run_commands(['suspend'], on_event=on_event)
        self.assertEqual(api.calls[1], ('resume', 'target'))

    def test_recycled_pid_is_rejected_before_suspending(self):
        api, events = self.run_commands([], expected_start=77)
        self.assertNotIn(('suspend', 'target'), api.calls)
        self.assertEqual(events, ['error'])

    def test_failed_suspend_never_resumes_an_unowned_suspension(self):
        api = FakeProcessAPI()
        api.fail_suspend = True
        api, events = self.run_commands(['suspend'], api)
        self.assertNotIn(('resume', 'target'), api.calls)
        self.assertIn('error', events)

    def test_exited_target_is_not_resumed(self):
        def on_event(event, api):
            if event == 'paused':
                api.target_alive = False
        api, _ = self.run_commands(['suspend'], on_event=on_event)
        self.assertNotIn(('resume', 'target'), api.calls)


class FakeSession:
    instances = []

    def __init__(self, pid):
        self.pid = pid
        self.name = f'game{pid}.exe'
        self.resumed = 0
        self.instances.append(self)

    def alive(self):
        return True

    def resume(self):
        self.resumed += 1


class PauseControllerTests(unittest.TestCase):
    def setUp(self):
        FakeSession.instances = []
        self.controller = PauseController(FakeSession)

    def tearDown(self):
        self.controller.close()

    def toggle(self, pid):
        self.controller.toggle(pid)
        self.controller._queue.join()

    def test_resume_after_alt_tab_uses_the_original_process(self):
        self.toggle(200)
        self.assertTrue(self.controller.status.paused)
        self.toggle(300)
        self.assertFalse(self.controller.status.paused)
        self.assertEqual([s.pid for s in FakeSession.instances], [200])
        self.assertEqual(FakeSession.instances[0].resumed, 1)

    def test_closing_the_controller_resumes_active_session(self):
        self.toggle(200)
        self.controller.close()
        self.assertEqual(FakeSession.instances[0].resumed, 1)

    def test_self_is_not_suspended(self):
        self.toggle(os.getpid())
        self.assertEqual(FakeSession.instances, [])


if __name__ == '__main__':
    unittest.main()


class FrozenGuardianTests(unittest.TestCase):
    def test_embedded_guardian_reuses_application_and_preserves_pipe_protocol(self):
        from unittest import mock
        import process_pause as pause
        api=FakeProcessAPI()
        with mock.patch.object(pause,'_process_api',return_value=api), \
             mock.patch.object(pause.sys,'frozen',True,create=True), \
             mock.patch.object(pause.sys,'executable',r'C:\ứng dụng & test\Point-Translate.exe'), \
             mock.patch.object(pause.subprocess,'CREATE_NO_WINDOW',0x08000000,create=True), \
             mock.patch.object(pause.subprocess,'Popen') as popen, \
             mock.patch.object(pause.GuardianSession,'_receive') as receive, \
             mock.patch.object(pause.threading,'Thread'):
            pause.GuardianSession(20)
        command=popen.call_args.args[0]
        self.assertEqual(command,[r'C:\ứng dụng & test\Point-Translate.exe','--pause-guardian',
                                  str(os.getpid()),'20','123456'])
        self.assertEqual([call.args[0] for call in receive.call_args_list],['ready','paused'])
        popen.return_value.stdin.write.assert_called_once_with('suspend\n')
        self.assertEqual(popen.call_args.kwargs['encoding'],'utf8')
        self.assertEqual(popen.call_args.kwargs['stdin'],pause.subprocess.PIPE)
