"""
Functional 测试公共工具类
verify_api_response / verify_success_status / attach_response_to_allure 来自 APIHelpers，
不在此处重复实现。
"""
import paramiko
from tests.api.bin.api_helpers import APIHelpers


class FunctionalHelpers(APIHelpers):
    """Functional 测试辅助工具类"""

    @staticmethod
    def execute_ssh_command(host, username, password, command, timeout=30):
        """执行 SSH 命令，返回 (output, error)"""
        try:
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(host, username=username, password=password, timeout=timeout)

            stdin, stdout, stderr = ssh.exec_command(command)
            output = stdout.read().decode("utf-8")
            error = stderr.read().decode("utf-8")

            ssh.close()

            if error:
                return None, f"SSH command error: {error}"
            return output, None

        except Exception as e:
            return None, f"Connection error: {str(e)}"


class BaseFunctionalTest(FunctionalHelpers):
    """Functional 测试基类，继承 Functional 辅助工具"""
    pass
