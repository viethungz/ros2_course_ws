from glob import glob
import os

from setuptools import find_packages, setup

package_name = 'my_py_pkg'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob(os.path.join('launch', '*'))),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='hung',
    maintainer_email='rfhung2k5@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            "my_first_node=my_py_pkg.my_first_node:main",
            "robot_news_station=my_py_pkg.robot_news_station:main",
            "smartphone=my_py_pkg.smart_phone:main",
            "number=my_py_pkg.number:main",
            "count=my_py_pkg.count:main",
            "edulite05=my_py_pkg.edulite05_node:main"
        ],
    },
)
