import unittest
from unittest import mock
import desktop_launcher as launcher


class DesktopStartupTests(unittest.TestCase):
    def test_existing_chrome_session_is_reused(self):
        with mock.patch.object(launcher,'browser_ready',return_value=True), mock.patch.object(launcher.subprocess,'Popen') as start:
            self.assertTrue(launcher.ensure_browser())
            start.assert_not_called()

    def test_first_launch_opens_dedicated_profile_without_shell_interpolation(self):
        with mock.patch.object(launcher,'browser_ready',side_effect=[False,True]), \
             mock.patch.object(launcher.app,'_chrome_path',return_value='C:/Program Files/Google/Chrome/chrome.exe'), \
             mock.patch.object(launcher.subprocess,'Popen') as start:
            self.assertTrue(launcher.ensure_browser())
            command=start.call_args.args[0]
            self.assertEqual(command[0],'C:/Program Files/Google/Chrome/chrome.exe')
            self.assertIn('--remote-debugging-port=9222',command)
            self.assertTrue(any(arg.startswith('--user-data-dir=') and arg.endswith('BotChromeProfile') for arg in command))
            self.assertNotIn('shell',start.call_args.kwargs)

    def test_custom_backend_does_not_launch_an_unrequested_browser(self):
        with mock.patch.object(launcher.app,'DEEPL_WEB_CDP_URL','http://192.0.2.1:9222'), \
             mock.patch.object(launcher,'browser_ready') as ready, mock.patch.object(launcher.subprocess,'Popen') as start:
            self.assertTrue(launcher.ensure_browser())
            ready.assert_not_called();start.assert_not_called()
