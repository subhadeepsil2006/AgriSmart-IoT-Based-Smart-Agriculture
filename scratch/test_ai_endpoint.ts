import axios from 'axios';

async function test() {
  try {
    const aiServiceUrl = 'http://127.0.0.1:8000';
    console.log(`Testing ${aiServiceUrl}/predict...`);
    const res = await axios.post(`${aiServiceUrl}/predict`, {
      imageUrl: 'https://res.cloudinary.com/demo/image/upload/sample.jpg'
    });
    console.log('Success:', res.data);
  } catch (err: any) {
    console.error('Error:', err.response?.status, err.response?.data);
  }
}

test();
